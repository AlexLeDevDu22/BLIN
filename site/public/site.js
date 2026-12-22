// The page: the scroll moves the camera through one world (world.js), and the visitor acts on it.
import {MACHINES, MODELS, fits, network, share, size} from "./giants.js";
import {FLOORS, GOLD, HIGH, KIND, RISE, World, clamp, lerp, rnd, road, rope, smooth} from "./world.js";
import {drawings} from "./stops.js";

const $ = (id) => document.getElementById(id), calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const CREW = ["studio", "gpu", "studio", "gaming", "mini", "studio", "gpu"];  // the machines of the story
const LAYERS = share(MODELS.kimi, CREW), N = CREW.length, IVORY = [0.96, 0.92, 0.85], RED = [1, 0.3, 0.22];
const sections = [...document.querySelectorAll("section")], names = sections.map((s) => s.dataset.scene);
const at = (name) => names.indexOf(name);
const SCENE = {hero: "ring", giant: "tower", cut: "slices", line: "line", break: "line", wake: "wake", world: "globe", proof: "globe", join: "globe"};

let world, wide = true, spots = [], y = scrollY, stage = 0, local = {}, born = 0;

// ---- where the camera is in each scene; u: how far the visitor has scrolled in it
const spot = [...Array(N).keys()].map((i) => road(i, N)), tall = LAYERS.map((n) => 0.9 + n * RISE);
const base = []; LAYERS.reduce((s, n, i) => (base[i] = s, s + n), 0);
function path(s) {  // the way of a word: up the face of a machine, then over to the next one
  const i = Math.min(N - 1, Math.floor(s)), f = s - i, [x, z] = spot[i];
  if (f < 0.5) return [x, lerp(0.9, tall[i] + 0.4, f * 2), z + 3.15];
  const k = smooth((f - 0.5) * 2), [x2, z2] = spot[i + 1] || [x + 14, z + 6];
  return [lerp(x, x2, k), lerp(tall[i] + 0.4, 0.9, k) + Math.sin(k * Math.PI) * 5, lerp(z, z2, k) + 3.15];
}
const END = 0.8;  // the part of the scene in which the word travels; then come the words of everybody else
const lead = (u) => { const v = clamp(u / END) * N, i = Math.floor(v), f = v - i; return i + (f < 0.7 ? f / 0.7 * 0.5 : 0.5 + (f - 0.7) / 0.3 * 0.5); };  // slow inside a machine, fast between two
const CAMERA = {
  hero: () => wide ? {eye: [-15, 4.2, 74], to: [0, 21, 0], fov: 0.68, shift: [0.42, 0.06]} : {eye: [-12, 5, 104], to: [0, 25, 0], fov: 0.74, shift: [0, 0.36]},
  giant: (u) => wide ? {eye: [lerp(-15, -8, u), 2.2, lerp(25, 21, u)], to: [0, lerp(15, 21, u), 0], fov: 0.95, shift: [0.42, -0.05]} : {eye: [-15, 2, lerp(34, 29, u)], to: [0, 18, 0], fov: 1.05, shift: [0.1, 0.24]},
  cut: (u) => wide ? {eye: [lerp(-48, -32, u), 34, lerp(80, 88, u)], to: [0, 24.5, 0], fov: 0.62, shift: [0.3, -0.02]} : {eye: [-46, 38, 112], to: [0, 23, 0], fov: 0.74, shift: [-0.2, 0.26]},
  line: (u) => {
    const p = path(Math.min(lead(u), N - 0.5)), k = smooth(clamp((u - END - 0.02) / 0.14)), d = wide ? 1 : 1.75;
    const near = {eye: [p[0] - 10 * d, 11 * d, p[2] + 25 * d], to: [p[0] + 3, 5, p[2] - 5]};
    const far = wide ? {eye: [-6, 30, 74], to: [0, 0, 0]} : {eye: [-16, 52, 92], to: [0, 0, 0]};
    return {eye: near.eye.map((v, i) => lerp(v, far.eye[i], k)), to: near.to.map((v, i) => lerp(v, far.to[i], k)), fov: 0.72, shift: wide ? [lerp(-0.06, 0, k), lerp(0.16, 0.24, k)] : [0, lerp(0.6, 0.34, k)], thick: lerp(0.0058, 0.0036, k)};
  },
  break: () => wide ? {eye: [0, 30, 72], to: [0, 0, 0], fov: 0.72, shift: [0, 0.26], thick: 0.0036} : {eye: [0, 42, 68], to: [0, 2, 0], fov: 0.8, shift: [0, 0.4], thick: 0.0045},
  wake: () => wide ? {eye: [30, 15, 58], to: [0, 16.6, 0], fov: 0.66, shift: [0.42, 0]} : {eye: [34, 22, 96], to: [0, 17, 0], fov: 0.74, shift: [0, 0.42]},
  world: () => wide ? {eye: [0, 25, 60], to: [0, 17, 0], fov: 0.66, shift: [0.52, 0.04]} : {eye: [0, 25, 82], to: [0, 17, 0], fov: 0.72, shift: [0, 0.44]},
  proof: () => wide ? {eye: [0, 25, 40], to: [0, 17, 0], fov: 0.66, shift: [0.62, -0.1]} : {eye: [0, 25, 74], to: [0, 17, 0], fov: 0.72, shift: [0, 0.5]},
  join: () => wide ? {eye: [0, 25, 44], to: [0, 17, 0], fov: 0.66, shift: [0.72, -0.42]} : {eye: [0, 25, 74], to: [0, 17, 0], fov: 0.72, shift: [0, 0.78]},
};
function camera() {
  const i = Math.floor(stage), k = smooth(stage - i), a = CAMERA[names[i]](local[names[i]] ?? 0), b = names[i + 1] ? CAMERA[names[i + 1]](0) : a;
  const c = Object.fromEntries(["eye", "to", "shift"].map((key) => [key, a[key].map((v, j) => lerp(v, b[key][j], k))]));
  const t = calm ? 0 : world.time;
  c.eye[0] += Math.sin(t * 0.17) * 1.6; c.eye[1] = Math.max(1.4, c.eye[1] + Math.sin(t * 0.23) * 0.5);
  return {...c, fov: lerp(a.fov, b.fov, k), thick: lerp(a.thick ?? 0.0058, b.thick ?? 0.0058, k)};
}

// ---- light that moves
function comet(s, size, color, a) {
  for (let i = 0; i < 9; i++) if (s - i * 0.028 > 0) world.spark(path(s - i * 0.028), size * (1 - i * 0.09), color, a * (1 - i / 9) ** 1.6);
}
function lineLights(k) {
  const u = local.line ?? 0, s = lead(u), t = world.time, crowd = names[Math.floor(stage)] === "line" ? smooth(clamp((u - END - 0.02) / 0.1)) : stage > at("line") ? 1 : 0;
  const glow = Array(N).fill(0);
  for (let i = 0; i < N - 1; i++) for (let j = 0; j < 10; j++) world.wire(path(i + 0.5 + j / 20), path(i + 0.5 + (j + 1) / 20), KIND[CREW[i]], 0.75 * k);
  if (s < N && crowd < 1) { comet(Math.max(0.02, s), 2.3, GOLD, k); glow[Math.min(N - 1, Math.floor(s))] = s % 1 < 0.56 ? 0.75 : 0.2; }
  if (crowd) for (let i = 0; i < 26; i++) {
    const w = (t * 1.5 + i * N / 26) % N, j = Math.floor(w);
    if (hurt[j] && hurt[j].down > 0.4 || j > 0 && hurt[j - 1] && hurt[j - 1].down > 0.4 && w % 1 < 0.3) continue;  // nothing goes through a machine that is down
    comet(w, i % 5 ? 1.9 : 2.6, i % 5 ? IVORY : GOLD, k * crowd * 0.8); if (w % 1 < 0.5) glow[j] = Math.min(0.55, glow[j] + 0.3 * crowd);
  }
  for (let i = 0; i < N; i++) {
    const h = hurt[i], w = world.part, o = i * 4;
    w[o] = lerp(w[o], glow[i], 0.16);
    w[o + 1] = h ? -h.down * (tall[i] + 1) : 0; w[o + 2] = h ? h.bad : 0; w[o + 3] = h ? 1 - h.down * 0.75 : 1;
  }
}
const threads = [...Array(innerWidth < 800 ? 46 : 84).keys()].map((i) => ({a: rnd(i * 6.1) * 6.283, b: 4.1 + rnd(i * 2.9) * 1.6, x: rnd(i * 8.3) * 6.283, r: 9 + rnd(i * 3.7) ** 0.7 * 46, kind: Object.values(KIND)[Math.floor(rnd(i * 3.1) * 4)]}));
function ringLights(k) {  // machines everywhere on the plain hold the ring, each by its own thread
  const t = world.time;
  threads.forEach((h, i) => {
    const foot = [Math.cos(h.x) * h.r, 0.1, Math.sin(h.x) * h.r], top = rope(h.a, h.b, 2.9, t), up = [lerp(foot[0], top[0], 0.12), top[1] * 0.62, lerp(foot[2], top[2], 0.12)];
    const on = (f) => foot.map((v, j) => (1 - f) ** 2 * v + 2 * f * (1 - f) * up[j] + f * f * top[j]);
    let old = foot; for (let j = 1; j <= 14; j++) { const now = on(j / 14); world.wire(old, now, h.kind, 0.34 * k * (0.25 + 0.75 * (j - 1) / 14), 0.34 * k * (0.25 + 0.75 * j / 14)); old = now; }
    const head = (t * (0.16 + rnd(i * 4.7) * 0.12) + rnd(i * 9.1)) % 1.25;
    for (let j = 0; j < 7; j++) { const f = head - j * 0.012; if (f > 0 && f < 1) world.spark(on(f), 1.5 - j * 0.15, j ? h.kind : IVORY, k * (1 - j / 7)); }
    world.spark(foot, 1.6, h.kind, 0.5 * k); if (head > 1) world.spark(top, 3.4, h.kind, k * (1.25 - head) * 3);
  });
}
function townLights(k, many) {  // the machines of the plain send their work to the tower, along the streets
  const t = world.time;
  for (let i = 0; i < many; i++) {
    const [x, , z] = world.town(i), gx = Math.sign(x) * 4.4, gz = Math.sign(z) * 4.4, a = Math.abs(x - gx), b = Math.abs(z - gz), up = 6 + rnd(i * 4.4) * (HIGH - 7), long = a + b + up;
    const head = ((t * 15 + rnd(i * 8.8) * 400) % (long + 30)), c = KIND[["studio", "gpu", "mini", "gaming"][Math.floor(rnd(i * 3.1) * 4)]];
    for (let j = 0; j < 7; j++) {
      const d = head - j * 0.75; if (d < 0 || d > long) continue;
      const p = d < a ? [lerp(x, gx, d / a), 0.25, z] : d < a + b ? [gx, 0.25, lerp(z, gz, (d - a) / b)] : [gx, d - a - b, gz];
      world.spark(p, 1.5 - j * 0.15, j ? c : IVORY, k * (1 - j / 7) * 0.9);
    }
  }
}
function globeLights(k) {
  const t = world.time, some = Math.ceil(world.chains.length * clamp(world.lit * 1.2));
  for (let c = 0; c < some; c++) {
    const chain = world.chains[c], head = (t * (0.5 + rnd(c) * 0.5) + rnd(c * 5) * chain.length) % (chain.length - 1);
    for (let i = 0; i < chain.length - 1; i++) {
      const a = chain[i], b = chain[i + 1], mid = a.map((v, j) => v + b[j]), l = Math.hypot(...mid);
      const m = world.spun(mid.map((v) => v / l), world.R * (1.02 + Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]) * 0.3)), p = world.spun(a, world.R * 1.01), q = world.spun(b, world.R * 1.01);
      let old = p; for (let j = 1; j <= 5; j++) { const f = j / 5, now = p.map((v, x) => (1 - f) ** 2 * v + 2 * f * (1 - f) * m[x] + f * f * q[x]); world.wire(old, now, GOLD, 0.55 * k); old = now; }
      if (Math.floor(head) === i) { const f = head - i; world.spark(p.map((v, x) => (1 - f) ** 2 * v + 2 * f * (1 - f) * m[x] + f * f * q[x]), 1.1, GOLD, k); }
    }
  }
}

// ---- break it: a machine is lost or lies, and another one takes its layers
const hurt = {};  // machine: {bad, down}, moved by its own clock
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
async function move(h, key, to, ms) { const from = h[key], t = performance.now(); for (let k = 0; k < 1;) { k = clamp((performance.now() - t) / ms); h[key] = lerp(from, to, smooth(k)); await wait(16); } }
async function harm(i, lies) {
  if (hurt[i]) return;
  const h = hurt[i] = {bad: 0, down: 0, beam: 0}, say = (html) => { $("broken").innerHTML = html; };
  if (lies) {
    say("It sends false results…"); await move(h, "bad", 0.55, 500); await wait(700);
    say("The network computes a part of its work again…"); await move(h, "beam", 1, 900); await wait(300);
    h.bad = 1; say("<b>Caught.</b> Banned, and its pay falls to zero."); await wait(700); h.beam = 0;
  } else { say("<b>Unplugged.</b>"); await move(h, "bad", 1, 200); }
  await move(h, "down", 1, 700); await wait(500);
  h.bad = 0; await move(h, "down", 0, 900);
  say(lies ? "<b>Caught, and replaced.</b> 25 seconds on our testnet." : "<b>Another machine has its layers.</b> 12 seconds on our testnet.");
  delete hurt[i];
}
const middle = () => { const free = [...Array(N).keys()].filter((i) => !hurt[i] && (wide || Math.abs(i - 5) < 2)); return free[Math.floor(Math.random() * free.length)]; };
$("unplug").onclick = () => { const i = middle(); if (i !== undefined) harm(i, false); };
$("lie").onclick = () => { const i = middle(); if (i !== undefined) harm(i, true); };
const breaking = () => stage > at("break") - 0.3 && stage < at("break") + 0.4;
function under(x, y) {  // the machine under the finger
  let best = -1, least = 70;
  for (let i = 0; i < N; i++) for (const h of [1, tall[i] / 2, tall[i]]) { const p = world.project([spot[i][0], h, spot[i][1]]), d = p ? Math.hypot(p[0] - x, p[1] - y) : 1e9; if (d < least) { least = d; best = i; } }
  return best;
}
addEventListener("click", (e) => { if (world && breaking() && !e.target.closest("a, button, input")) { const i = under(e.clientX, e.clientY); if (i >= 0) harm(i, false); } });

// ---- wake a giant: the visitor picks the machines
let model = MODELS.kimi, crew = [], awake = false, filling = 0, bursts = [];
const giga = (v) => `${Math.round(v).toLocaleString("en")}&nbsp;GB`, plural = (n, word) => `${n} ${word}${n > 1 ? "s" : ""}`;
function held() { let left = model.layers; return crew.map((m) => { const n = Math.min(left, fits(model, m)); left -= n; return n; }); }
function floors(layers) {  // which machine lights each floor of the tower
  const out = []; crew.forEach((m, i) => { for (let n = 0; n < layers[i]; n++) out.push(m); });
  return [...Array(FLOORS).keys()].map((f) => out[Math.floor(f * model.layers / FLOORS)]);
}
function showCrew() {
  const holds = held(), k = holds.reduce((a, b) => a + b, 0) / model.layers;
  awake = k === 1;
  world?.fill(floors(awake ? share(model, crew) : holds), awake);
  $("held").replaceChildren(...crew.map((m, i) => { const s = document.createElement("i"); s.className = m; s.style.flexGrow = holds[i]; return s; }), Object.assign(document.createElement("i"), {style: `flex-grow:${model.layers * (1 - k)}`}));
  document.querySelectorAll("[data-add]").forEach((b) => { b.disabled = awake; b.querySelector("span").textContent = `+${plural(fits(model, b.dataset.add), "layer")}`; });
  $("fill").hidden = awake; $("again").hidden = !crew.length;
  $("woken").innerHTML = awake ? `<b>Awake.</b> ${crew.length} machines hold ${model.name}. None could alone.`
    : crew.length ? `${plural(crew.length, "machine")}, <b>${giga(k * size(model))}</b> of ${giga(size(model))}.` : `Asleep. It needs <b>${giga(size(model))}</b>. Add machines.`;
  return k;
}
function add(kind) {
  if (awake) return;
  crew.push(kind);
  const k = showCrew(), t = world?.time ?? 0;
  bursts.push({y: k * HIGH, color: KIND[kind], t, big: false});
  if (awake) { stop(); bursts.push({y: 0, color: GOLD, t, big: true}); }
}
function stop() { clearInterval(filling); filling = 0; }
function restart() { stop(); crew = []; showCrew(); }
document.querySelectorAll("[data-add]").forEach((b) => { b.onclick = () => { stop(); add(b.dataset.add); }; });
$("fill").onclick = () => { stop(); filling = setInterval(() => { const r = Math.random(); add(r < 0.16 ? "studio" : r < 0.55 ? "gpu" : r < 0.75 ? "mini" : "gaming"); }, 150); };
$("again").onclick = restart;
for (const b of document.querySelectorAll("[data-model]")) b.onclick = () => {
  model = MODELS[b.dataset.model]; restart(); showNetwork();
  document.querySelectorAll("[data-model]").forEach((o) => o.setAttribute("aria-pressed", o === b));
};
function wakeLights(k) {
  const t = world.time;
  bursts = bursts.filter((b) => t - b.t < (b.big ? 2.4 : 0.9));
  for (const b of bursts) {
    const a = (t - b.t) / (b.big ? 2.4 : 0.9), n = b.big ? 90 : 26;
    for (let i = 0; i < n; i++) {
      const g = rnd(i * 3.7) * 6.28, r = b.big ? 5.5 + a * 9 * rnd(i) : 5 + (1 - a) * 5;
      world.spark([Math.cos(g) * r, b.big ? a * HIGH * (0.5 + rnd(i * 1.9)) : b.y + (rnd(i * 2.3) - 0.5) * 1.6 + (1 - a) ** 2 * 2, Math.sin(g) * r], b.big ? 1.5 : 1.1, b.color, k * (1 - a));
    }
  }
  if (awake) for (let i = 0; i < 40; i++) { const f = (t * 0.35 + rnd(i)) % 1, g = rnd(i * 7) * 6.28; world.spark([Math.cos(g) * 5.9, f * HIGH, Math.sin(g) * 5.9], 0.9, GOLD, k * Math.sin(f * Math.PI)); }
}

// ---- thousands of machines
const range = $("many-machines"), short = (v) => { const p = 10 ** Math.max(0, Math.floor(Math.log10(v)) - 2); return Math.round(v / p) * p; };
const words = (v) => v >= 1e9 ? `${short(v / 1e8) / 10 >= 10 ? Math.round(v / 1e9) : (v / 1e9).toFixed(1)} billion` : `${Math.round(v / 1e6)} million`;
function showNetwork() {
  const n = short(10 ** range.value), r = network(model, n);
  $("machines").textContent = n.toLocaleString("en"); $("which").textContent = model.name;
  $("tokens").textContent = words(r.all * 86400); $("people").textContent = short(r.people).toLocaleString("en"); $("copies").textContent = r.lines.toLocaleString("en");
  range.style.setProperty("--v", `${(range.value - range.min) / (range.max - range.min) * 100}%`);
  range.setAttribute("aria-valuetext", `${n.toLocaleString("en")} machines`);
}
let touched = calm, grown = 0;
range.addEventListener("input", () => { touched = true; showNetwork(); });
function grow(dt) {  // the first time, the network grows by itself
  if (touched || stage < at("world") - 0.35) return;
  grown = Math.min(1, grown + dt / 3.2); range.value = lerp(2, 4, smooth(grown)); showNetwork(); touched = grown === 1;
}

// ---- names of the machines, on their part of the model
const tags = CREW.map((m) => { const s = document.createElement("span"); s.textContent = MACHINES[m].name; $("labels").append(s); return s; });
function labels() {
  const k = clamp(1 - Math.abs(stage - at("cut")) * 3.2);
  tags.forEach((s, i) => {
    const p = k && world.project([5.4, (base[i] + LAYERS[i] / 2) * RISE + i * 2.3, 3]);
    s.style.opacity = p ? k : 0; if (p) s.style.transform = `translate(${p[0] + 14}px, ${p[1] - 8}px)`;
  });
}

// ---- what the word meets in each machine
const stops = [...document.querySelectorAll("#stops li")], draw = drawings(CREW, LAYERS);
let shown = -1, since = 0;
function showStops() {
  const v = clamp((local.line ?? 0) / END) * N, i = Math.min(N - 1, Math.floor(v)), f = v - i, open = stage > at("line") - 0.25 && names[Math.floor(stage)] !== "break" && v < N;
  const now = open && f < 0.86 ? i : -1;
  if (now !== shown) { stops.forEach((s, j) => s.classList.toggle("on", j === now)); shown = now; since = world.time; }
  if (now < 0) return;
  const c = stops[now].querySelector("canvas"), dpr = Math.min(devicePixelRatio || 1, 2), w = c.clientWidth, h = c.clientHeight, g = c.getContext("2d");
  if (c.width !== Math.round(w * dpr)) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); }
  g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h); draw[now](g, w, h, calm ? 1.9 : world.time - since + 0.2);
}

// ---- install
$("copy").onclick = async () => {
  try { await navigator.clipboard.writeText($("command").textContent); $("copy").textContent = "Copied"; }
  catch { getSelection().selectAllChildren($("command")); $("copy").textContent = "Selected"; }  // no right to the clipboard
  setTimeout(() => { $("copy").textContent = "Copy"; }, 2000);
};

// ---- one loop
function measure() { wide = innerWidth > 800 && innerWidth > innerHeight; spots = sections.map((s) => [s.offsetTop, s.offsetHeight]); }
function scrolled() {
  const v = innerHeight; let i = spots.findIndex(([a, h]) => y < a + h); if (i < 0) i = spots.length - 1;
  const [a, h] = spots[i]; stage = Math.min(spots.length - 1, i + clamp((y - (a + h - v)) / v));
  spots.forEach(([b, l], j) => { local[names[j]] = clamp((y - b) / Math.max(1, l - v)); });
  const u = names[i] === "line" ? local.line : i > at("line") ? 1 : 0, word = u >= END - 0.02;
  $("word").style.color = word ? "" : "transparent"; $("word").style.borderColor = word ? "transparent" : "";
  const swap = smooth(clamp((u - END - 0.05) / 0.05));
  $("one").style.opacity = 1 - swap; $("many").style.opacity = swap; $("one").inert = swap > 0.5; $("many").inert = swap <= 0.5;
}
let last = 0, slow = 0.016;
function frame(now) {
  const dt = Math.min(0.05, (now - last) / 1000 || 0.016); last = now;
  if (now > 6000) slow = lerp(slow, dt, 0.008); if (slow > 0.026 && world.sharp > 0.5) { world.sharp -= 0.17; slow = 0.016; }  // a slow graphics card gets fewer pixels
  if (!document.hidden) {
    y = calm || Math.abs(scrollY - y) > innerHeight * 3 ? scrollY : lerp(y, scrollY, 1 - Math.exp(-dt * 9));
    scrolled(); grow(dt);
    world.time += calm ? 0 : dt; world.turn += calm ? 0 : dt * 0.07; world.fade = Math.min(1, world.fade + dt * 1.2); born = Math.min(1, born + dt / 2.6);
    world.lit = lerp(world.lit, stage < at("world") + 0.5 ? clamp((range.value - 1.6) / 3.4, 0.03, 1) ** 1.6 : 0.8, 0.06);
    const i = Math.floor(stage), k = stage - i, from = SCENE[names[i]], to = SCENE[names[i + 1]] ?? from;
    world.sparks.length = world.wires.length = 0;
    const part = (name) => (SCENE[names[i]] === name ? 1 - (from === to ? 0 : clamp(k * 2.5)) : to === name ? clamp(k * 2.5 - 1.5) : 0);
    const onLine = part("line"), onGlobe = part("globe"), onWake = part("wake");
    if (onLine) lineLights(onLine); if (onGlobe) globeLights(onGlobe); if (onWake) { wakeLights(onWake); if (awake) townLights(onWake, 90); }
    const onTower = part("tower"), onRing = part("ring"); if (onTower) townLights(onTower, 110); if (onRing) ringLights(onRing * clamp(born * 3 - 2));
    for (const [j, h] of Object.entries(hurt)) if (h.beam && onLine) for (let b = 0; b < 26; b++) world.spark([spot[j][0], tall[j] + b * 0.9 * h.beam, spot[j][1]], 2.2, IVORY, 0.35 * h.beam * onLine);
    const ball = from === "globe" ? 1 : to === "globe" ? smooth(clamp(k * 1.6 - 0.5)) : 0, cam = camera();
    const intro = born < 1 && stage < 1 && !calm;
    world.warm = names[i] === "wake" ? lerp(world.warm, awake ? 2.2 : 0.5, 0.05) : lerp(world.warm, 1, 0.05);
    world.draw({from: intro ? "scatter" : from, to: intro ? "ring" : to, k: intro ? born : k, cam, tint: onLine, floor: 1 - ball, ball, lift: from === "tower" && to === "slices" ? 2 : 9, thick: ball ? lerp(cam.thick, 0.001, ball) : cam.thick});
    labels(); showStops();
  }
  requestAnimationFrame(frame);
}
addEventListener("pointermove", (e) => { document.body.style.cursor = world && breaking() && under(e.clientX, e.clientY) >= 0 ? "pointer" : ""; });
addEventListener("resize", measure);

measure(); scrolled(); showCrew(); showNetwork();
try {
  const cities = await (await fetch("cities.json")).json();
  world = new World($("world"), {parts: LAYERS, kinds: CREW, cities, small: innerWidth < 800});
  if (scrollY > innerHeight) born = 1;
  showCrew(); $("world").addEventListener("webglcontextlost", () => document.documentElement.classList.add("still"));
  requestAnimationFrame(frame);
  window.blin = {world};  // for the pictures of the page
} catch (e) { console.warn(e); document.documentElement.classList.add("still"); $("many").inert = false; }
