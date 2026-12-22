// The page: the scroll moves the camera through one world (world.js), and the visitor acts on it.
import {MACHINES, MODELS, fits, network, share, size} from "./giants.js";
import {FLOORS, GOLD, HIGH, KIND, RISE, World, clamp, lerp, rnd, road, smooth} from "./world.js";
import {drawings} from "./stops.js";
import {streams} from "./streams.js";
import {flight} from "./fly.js";
import {game} from "./break.js";
import {follow} from "./chain.js";

const $ = (id) => document.getElementById(id), calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const CREW = ["studio", "gpu", "studio", "gaming", "mini", "studio", "gpu"];  // the machines of the story
const LAYERS = share(MODELS.kimi, CREW), N = CREW.length, IVORY = [0.96, 0.92, 0.85], RED = [1, 0.3, 0.22];
const sections = [...document.querySelectorAll("section")], names = sections.map((s) => s.dataset.scene);
const at = (name) => names.indexOf(name);
const SCENE = {hero: "ring", giant: "tower", cut: "slices", line: "line", break: "line", wake: "wake", world: "globe", proof: "globe", join: "globe"};

let world, wide = true, spots = [], y = scrollY, stage = 0, local = {}, born = 0, you, current, broken, play = {flow: 0, shake: 0, scan: []};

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
  hero: () => wide ? {eye: [-15, 4.2, 74], to: [0, 21, 0], fov: 0.68, shift: [0.42, 0.06]} : {eye: [-14, 7, 122], to: [0, 23, 0], fov: 0.74, shift: [0, 0.44]},
  giant: (u) => {  // at its foot, then far enough to see how little one graphics card holds
    const k = smooth(clamp((u - 0.4) / 0.24)), v = clamp(u / 0.4), a = wide ? {eye: [lerp(-15, -9, v), 2.2, lerp(25, 21, v)], to: [0, lerp(15, 21, v), 0], shift: [0.42, -0.05]} : {eye: [-15, 2, lerp(34, 29, v)], to: [0, 18, 0], shift: [0.1, 0.24]};
    const b = wide ? {eye: [-20, 7, 33], to: [0, 12.5, 0], shift: [0.4, 0]} : {eye: [-24, 9, 52], to: [0, 14, 0], shift: [0, 0.34]}, mix = (key) => a[key].map((x, i) => lerp(x, b[key][i], k));
    return {eye: mix("eye"), to: mix("to"), shift: mix("shift"), fov: 0.95};
  },
  cut: (u) => wide ? {eye: [lerp(-48, -32, u), 34, lerp(80, 88, u)], to: [0, 24.5, 0], fov: 0.62, shift: [0.3, -0.02]} : {eye: [-46, 38, 112], to: [0, 23, 0], fov: 0.74, shift: [-0.2, 0.26]},
  line: (u) => {
    const p = path(Math.min(lead(u), N - 0.5)), k = smooth(clamp((u - END - 0.02) / 0.14)), d = wide ? 1 : 1.75;
    const near = {eye: [p[0] - 10 * d, 11 * d, p[2] + 25 * d], to: [p[0] + 3, 5, p[2] - 5]};
    const far = wide ? {eye: [-6, 30, 74], to: [0, 0, 0]} : {eye: [-16, 52, 92], to: [0, 0, 0]};
    return {eye: near.eye.map((v, i) => lerp(v, far.eye[i], k)), to: near.to.map((v, i) => lerp(v, far.to[i], k)), fov: 0.72, shift: wide ? [lerp(-0.06, 0, k), lerp(0.16, 0.24, k)] : [0, lerp(0.6, 0.34, k)], thick: lerp(0.0058, 0.0036, k)};
  },
  break: () => wide ? {eye: [0, 19, 67 * Math.max(1, 1.7 * innerHeight / innerWidth)], to: [0, 3.5, 0], fov: 0.8, shift: [0, 0.42], thick: 0.0034} : {eye: [-52, 44, 62], to: [1, 0, -1], fov: 0.74, shift: [0, 0.46], thick: 0.0034},  // on a phone, the line goes away from the visitor
  wake: () => wide ? {eye: [30, 15, 58], to: [0, 16.6, 0], fov: 0.66, shift: [0.42, 0]} : {eye: [34, 22, 96], to: [0, 17, 0], fov: 0.74, shift: [0, 0.42]},
  world: () => wide ? {eye: [0, 25, 60], to: [0, 17, 0], fov: 0.66, shift: [0.52, 0.04]} : {eye: [0, 25, 82], to: [0, 17, 0], fov: 0.72, shift: [0, 0.44]},
  proof: () => wide ? {eye: [0, 25, 40], to: [0, 17, 0], fov: 0.66, shift: [0.62, -0.1]} : {eye: [0, 25, 74], to: [0, 17, 0], fov: 0.72, shift: [0, 0.5]},
  join: () => {  // over the place where the visitor is
    const lat = you ? Math.asin(you.p[1]) : 0.7, far = wide ? 33 : 40, to = [0, 17 + 15 * Math.sin(lat), 15 * Math.cos(lat)];
    return {eye: [0, to[1] + Math.sin(lat * 0.7) * far, to[2] + Math.cos(lat * 0.7) * far], to, fov: 0.66, shift: wide ? [0.5, 0.12] : [0, 0.66]};
  },
};
// between two scenes the camera does not slide, it flies: [how far it leaves the straight way, how much it leans]
const SWOOP = {giant: [[20, 12, -6], 0.2], cut: [[-10, -14, 8], -0.14], line: [[10, -4, -8], 0.18], break: [[0, -8, 6], -0.07], wake: [[-20, -10, -20], -0.2], world: [[10, 22, 20], 0.16], proof: [[-9, 2, 0], -0.08], join: [[9, -3, 0], 0.08]};
function camera() {
  const i = Math.floor(stage), f = stage - i, k = smooth(f), a = CAMERA[names[i]](local[names[i]] ?? 0), b = names[i + 1] ? CAMERA[names[i + 1]](0) : a;
  const c = Object.fromEntries(["eye", "to", "shift"].map((key) => [key, a[key].map((v, j) => lerp(v, b[key][j], k))]));
  const t = calm ? 0 : world.time, [off, lean] = SWOOP[names[i + 1]] ?? [[0, 0, 0], 0], mid = calm ? 0 : Math.sin(f * Math.PI) ** 2, shake = calm ? 0 : play.shake;
  c.eye = c.eye.map((v, j) => v + off[j] * mid * (wide ? 1 : 0.6)); c.eye[0] += Math.sin(t * 0.17) * 1.6 + Math.sin(t * 71) * shake * 0.5;
  c.eye[1] = Math.max(1.4, c.eye[1] + Math.sin(t * 0.23) * 0.5 + Math.sin(t * 93) * shake * 0.4);
  return {...c, roll: lean * mid, fov: lerp(a.fov, b.fov, k) + mid * 0.22, thick: lerp(a.thick ?? 0.0058, b.thick ?? 0.0058, k)};
}

// ---- light that moves
function comet(s, size, color, a) {
  for (let i = 0; i < 9; i++) if (s - i * 0.028 > 0) world.spark(path(s - i * 0.028), size * (1 - i * 0.09), color, a * (1 - i / 9) ** 1.6);
}
function lineLights(k) {
  const u = local.line ?? 0, s = lead(u), crowd = names[Math.floor(stage)] === "line" ? smooth(clamp((u - END - 0.02) / 0.1)) : stage > at("line") ? 1 : 0;
  const glow = Array(N).fill(0), liar = broken.wrongFrom();
  const lost = (i) => Boolean(broken.down[i]) && !broken.down[i].lies;
  for (let i = 0; i < N - 1; i++) for (let j = 0; j < 10; j++) world.wire(path(i + 0.5 + j / 20), path(i + 0.5 + (j + 1) / 20), KIND[CREW[i]], (lost(i) || lost(i + 1) ? 0.1 : 0.75) * k);
  if (s < N && crowd < 1) { comet(Math.max(0.02, s), 2.3, GOLD, k); glow[Math.min(N - 1, Math.floor(s))] = s % 1 < 0.56 ? 0.75 : 0.2; }
  if (crowd) for (let i = 0; i < 26; i++) {
    const w = (play.flow + i * N / 26) % N, j = Math.floor(w); if (lost(j)) continue;  // nothing goes through a machine that is lost
    comet(w, i % 5 ? 1.9 : 2.6, liar >= 0 && w > liar + 0.3 ? RED : i % 5 ? IVORY : GOLD, k * crowd * 0.8); if (w % 1 < 0.5) glow[j] = Math.min(0.55, glow[j] + 0.3 * crowd);
  }
  for (let i = 0; i < N; i++) {
    const [x, z] = spot[i], d = broken.down[i];
    world.part[i * 4] = lerp(world.part[i * 4], glow[i], 0.16);
    for (let b = 0; b < 40 * (play.scan[i] ?? 0); b++) world.spark([x, b * 0.75, z], 3.4, IVORY, 0.4 * k);  // the network checks it
    if (lost(i) && d.t < 0.8) for (let j = 0; j < 44; j++) {  // it has just been lost
      const a = d.t / 0.8, g = rnd(j * 3.3 + i) * 6.283, r = 3 + (1 - (1 - a) ** 3) * (5 + 12 * rnd(j * 1.7));
      world.spark([x + Math.cos(g) * r, tall[i] * rnd(j * 5.1) + a * (1 - a) * 16 * rnd(j * 2.2), z + Math.sin(g) * r], 1.7, j % 3 ? KIND[CREW[i]] : IVORY, k * (1 - a));
    }
  }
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

// ---- your machine, on the globe: the time zone of the browser says about where; nothing is sent
async function findYou() {
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone, place = (await (await fetch("zones.json")).json())[zone]; if (!place) return;
  const [lat, lon] = place.slice(0, 2).map((v) => v * Math.PI / 180), p = [Math.cos(lat) * Math.cos(lon), Math.sin(lat), -Math.cos(lat) * Math.sin(lon)];
  const far = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]), others = [];
  for (const q of world.points.slice(0, 2500).sort((a, b) => far(a, p) - far(b, p))) if ([p, ...others].every((o) => far(o, q) > 0.125) && others.push(q) === 6) break;
  const east = [Math.sin(lon), 0, Math.cos(lon)].map((v) => -v), way = (q) => Math.atan2(q[1] - p[1], q.reduce((s, v, i) => s + (v - p[i]) * east[i], 0)); others.sort((a, b) => way(a) - way(b));  // a line that goes round, and does not cross itself
  you = {p, others, turn: Math.atan2(-p[0], p[2])};
  $("city").textContent = place[2] ?? zone.split("/").at(-1).replaceAll("_", " "); $("near").hidden = false; fly.measure();
}
function yourLights(k) {
  const t = world.time, R = world.R * 1.01, line = [you.p, ...you.others];
  for (let i = 0; i < line.length; i++) {
    const a = line[i], b = line[(i + 1) % line.length], mid = a.map((v, j) => v + b[j]), l = Math.hypot(...mid), p = world.spun(a, R), q = world.spun(b, R), m = world.spun(mid.map((v) => v / l), world.R * (1.03 + 0.35 * Math.hypot(...a.map((v, j) => v - b[j]))));
    const on = (f) => p.map((v, j) => (1 - f) ** 2 * v + 2 * f * (1 - f) * m[j] + f * f * q[j]);
    for (let j = 0; j < 12; j++) world.wire(on(j / 12), on((j + 1) / 12), GOLD, 1.5 * k);
    const head = (t * 0.9) % line.length - i; for (let j = 0; j < 8; j++) { const f = head - j * 0.05; if (f > 0 && f < 1) world.spark(on(f), 1.5 - j * 0.13, j ? GOLD : IVORY, k * (1 - j / 8)); }
    world.spark(p, i ? 1.3 : 2.2, i ? IVORY : GOLD, k);
  }
  const [x, y, z] = you.p, h = Math.hypot(x, z), e = [-z / h, 0, x / h], n = [-x * y / h, h, -z * y / h];
  for (let c = 0; c < 2; c++) {  // rings that grow around you
    const f = (t * 0.45 + c / 2) % 1, on = (a) => world.spun(you.p.map((v, j) => v + (e[j] * Math.cos(a) + n[j] * Math.sin(a)) * f * 0.11), R);
    for (let j = 0; j < 32; j++) world.wire(on(j / 32 * 6.2832), on((j + 1) / 32 * 6.2832), GOLD, 1.4 * k * (1 - f));
  }
}

// ---- break it: the game (break.js)
const breaking = () => Boolean(world) && stage > at("break") - 0.25 && stage < at("break") + 0.25;
function boxes() {  // where each machine is on the screen
  return spot.map(([x, z], i) => {
    const p = [-3, 3].flatMap((a) => [-3, 3].flatMap((b) => [0, tall[i]].map((h) => world.project([x + a, h, z + b])))); if (p.includes(null)) return null;
    const xs = p.map((v) => v[0]), ys = p.map((v) => v[1]); const m = wide ? 4 : 12; return [Math.min(...xs) - m, Math.min(...ys) - m, Math.max(...xs) + m, Math.max(...ys) + m];
  });
}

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
const gold = (text) => { const s = document.createElement("span"); s.className = "gold"; s.textContent = text; $("labels").append(s); return s; }, oneCard = gold("One 96 GB graphics card"), here = gold("You");
const card = () => names[Math.floor(stage)] === "giant" ? smooth(clamp((local.giant - 0.5) / 0.12)) * (1 - clamp((stage - at("giant")) * 4)) : 0;
function labels() {
  const k = clamp(1 - Math.abs(stage - at("cut")) * 3.2), put = (s, k, at, x, y) => { const p = k && world.project(at); s.style.opacity = p ? k : 0; if (p) s.style.transform = `translate(${p[0] + x}px, ${p[1] + y}px)`; };
  tags.forEach((s, i) => put(s, k, [5.4, (base[i] + LAYERS[i] / 2) * RISE + i * 2.3, 3], 14, -8));
  wide ? put(oneCard, card(), [4.4, 2.5 * RISE, 4.4], 16, -12) : put(oneCard, card(), [-4.2, 5 * RISE, 4.2], 6, -26); put(here, you ? clamp((stage - at("join") + 0.3) * 4) : 0, you ? world.spun(you.p, world.R * 1.01) : null, 14, -34);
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

// ---- the film
$("film").addEventListener("click", (e) => { if (e.target === $("film")) $("film").close(); });
$("film").addEventListener("close", () => $("movie").pause());
for (const a of document.querySelectorAll("[data-film]")) a.onclick = (e) => {
  e.preventDefault(); const v = $("movie"); v.src ||= innerWidth < 800 ? "blin-phone.mp4" : "blin.mp4"; $("film").showModal(); v.play().catch(() => {});
};

// ---- the chain, live
let asked = false;
function live() {
  if (asked || stage < at("world")) return;
  asked = true;
  follow((block, ago) => {
    const m = Math.round(ago / 60); $("block").textContent = block.toLocaleString("en");
    $("pay").textContent = m < 120 ? `The pay was last written ${m < 2 ? "a moment" : `${m} minutes`} ago.` : "";
    if ($("chain").hidden) { $("chain").hidden = false; fly.measure(); }
  });
}

// ---- install
$("copy").onclick = async () => {
  try { await navigator.clipboard.writeText($("command").textContent); $("copy").textContent = "Copied"; }
  catch { getSelection().selectAllChildren($("command")); $("copy").textContent = "Selected"; }  // no right to the clipboard
  setTimeout(() => { $("copy").textContent = "Copy"; }, 2000);
};

// ---- one loop
const fly = flight(sections.map((s) => s.querySelector(".pin")));
const TURN = {giant: [0.4, 0.56], line: [END + 0.02, END + 0.12]};  // the scenes with two texts: when the second takes the place of the first
function measure() { wide = innerWidth > 800 && innerWidth > innerHeight; spots = sections.map((s) => [s.offsetTop, s.offsetHeight]); fly.measure(); }
function where({scene, turn}) {  // -1: this text is still far ahead, 0: here, 1: gone
  let x = (stage - scene) * (calm ? 1 : 1.9); const two = TURN[names[scene]];
  if (two && x > -1 && x < 1) { const f = (local[names[scene]] - two[0]) / (two[1] - two[0]); x = turn ? Math.max(x, 0) + clamp((f - 0.4) / 0.6) - 1 : x < 0 ? x : Math.max(x, clamp(f / 0.6)); }
  return calm ? Math.round(clamp(x, -1, 1)) : x;
}
function scrolled() {
  const v = innerHeight; let i = spots.findIndex(([a, h]) => y < a + h); if (i < 0) i = spots.length - 1;
  const [a, h] = spots[i]; stage = Math.min(spots.length - 1, i + clamp((y - (a + h - v)) / v));
  spots.forEach(([b, l], j) => { local[names[j]] = clamp((y - b) / Math.max(1, l - v)); });
  const u = names[i] === "line" ? local.line : i > at("line") ? 1 : 0, word = u >= END - 0.02;
  $("word").style.color = word ? "" : "transparent"; $("word").style.borderColor = word ? "transparent" : "";
}
let last = 0, slow = 0.016, rush = 0;
function frame(now) {
  const dt = Math.min(0.05, (now - last) / 1000 || 0.016); last = now;
  if (now > 6000) slow = lerp(slow, dt, 0.008); if (slow > 0.026 && world.sharp > 0.5) { world.sharp -= 0.17; slow = 0.016; }  // a slow graphics card gets fewer pixels
  if (!document.hidden && !$("film").open) {
    const before = y; y = calm || Math.abs(scrollY - y) > innerHeight * 3 ? scrollY : lerp(y, scrollY, 1 - Math.exp(-dt * 7));
    scrolled(); grow(dt); live(); play = broken.step(dt, breaking());
    rush = calm ? 0 : lerp(rush, clamp(Math.abs(y - before) / dt / innerHeight / 2.2) * Math.sin((stage % 1) * Math.PI), 0.2);
    world.time += calm ? 0 : dt; world.fade = Math.min(1, world.fade + dt * 1.2); born = Math.min(1, born + dt / 2.6);
    world.lit = lerp(world.lit, stage < at("world") + 0.5 ? clamp((range.value - 1.6) / 3.4, 0.03, 1) ** 1.6 : stage < at("join") - 0.5 ? 0.8 : 0.16, 0.06);
    const home = you ? smooth(clamp(stage - at("proof"))) : 0, turn = home && ((you.turn - world.turn) % 6.2832 + 9.4248) % 6.2832 - 3.1416;  // the globe shows where you are
    world.turn += calm ? turn * home : dt * 0.07 * (1 - home) + turn * home * (1 - Math.exp(-dt * 3));
    const i = Math.floor(stage), k = stage - i, from = SCENE[names[i]], to = SCENE[names[i + 1]] ?? from;
    world.sparks.length = world.wires.length = 0;
    const part = (name) => (SCENE[names[i]] === name ? 1 - (from === to ? 0 : clamp(k * 2.5)) : to === name ? clamp(k * 2.5 - 1.5) : 0);
    const onLine = part("line"), onGlobe = part("globe"), onWake = part("wake");
    if (onLine) lineLights(onLine); if (onGlobe) globeLights(onGlobe); if (onWake) { wakeLights(onWake); if (awake) townLights(onWake, 90); }
    const onTower = part("tower"), onRing = part("ring"); if (onTower) townLights(onTower, 110); if (onRing) current(onRing * clamp(born * 3 - 2)); if (onGlobe && home) yourLights(onGlobe * home);
    const ball = from === "globe" ? 1 : to === "globe" ? smooth(clamp(k * 1.6 - 0.5)) : 0, cam = camera();
    const intro = born < 1 && stage < 1 && !calm;
    world.warm = names[i] === "wake" ? lerp(world.warm, awake ? 2.2 : 0.5, 0.05) : lerp(world.warm, 1, 0.05);
    world.draw({from: intro ? "scatter" : from, to: intro ? "ring" : to, k: intro ? born : k, cam, tint: onLine, floor: 1 - ball, ball, lift: from === to ? 0 : to === "slices" ? 2 : 9, order: intro || to === "slices" || to === "globe" ? -1 : 1, card: card(), rush, thick: ball ? lerp(cam.thick, 0.001, ball) : cam.thick});
    fly.move(where, [(cam.shift[0] / 2 + 0.5) * innerWidth, (0.5 - cam.shift[1] / 2) * innerHeight]); document.body.classList.toggle("game", breaking());
    labels(); showStops();
  }
  requestAnimationFrame(frame);
}
addEventListener("resize", measure);

measure(); scrolled(); showCrew(); showNetwork();
try {
  const cities = await (await fetch("cities.json")).json();
  world = new World($("world"), {parts: LAYERS, kinds: CREW, cities, small: innerWidth < 800});
  current = streams(world, innerWidth < 800); broken = game({world, kinds: CREW, boxes, open: breaking, calm});
  document.documentElement.classList.add("live"); measure(); if (scrollY > innerHeight) born = 1; if (!touched) { range.value = 2; showNetwork(); } findYou().catch(() => {});
  showCrew(); $("world").addEventListener("webglcontextlost", still);
  requestAnimationFrame(frame);
  window.blin = {world, CAMERA, boxes};  // for the pictures of the page
} catch (e) { console.warn(e); still(); }
function still() {  // no 3D: the words one after the other, over a picture
  document.documentElement.classList.remove("live"); document.documentElement.classList.add("still");
  document.querySelectorAll(".pin, .pin *").forEach((e) => { e.style.transform = e.style.opacity = e.style.visibility = ""; });
}
