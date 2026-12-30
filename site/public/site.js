// The page: a push of the wheel takes the visitor to the next stop (steps.js), and the camera flies there through one world (world.js).
import {MACHINES, MODELS, fits, network, share, size} from "./giants.js";
import {FLOORS, GOLD, HIGH, KIND, RISE, World, clamp, lerp, rnd, road, smooth} from "./world.js";
import {Way, pushes} from "./steps.js";
import {drawings} from "./stops.js";
import {MOUTHS, streams} from "./streams.js";
import {game} from "./break.js";
import {follow} from "./chain.js";
import {city} from "./city.js";

const $ = (id) => document.getElementById(id), calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const CREW = ["studio", "gpu", "studio", "gaming", "mini", "studio", "gpu"];  // the machines of the story
const LAYERS = share(MODELS.kimi, CREW), N = CREW.length, IVORY = [0.96, 0.92, 0.85], RED = [1, 0.3, 0.22];
// the stops, in order: one for each scene, but one for each machine that the word crosses. Before them all, the plain without the words
const STOPS = [{name: "start", u: 0}, ...[...document.querySelectorAll("section")].flatMap((s) => [...Array(s.dataset.scene === "line" ? N : 1).keys()].map((u) => ({name: s.dataset.scene, u, id: s.id, pin: s.querySelector(".pin")})))];
STOPS.forEach((s, i) => { s.i = i; });
const at = (name) => STOPS.findIndex((s) => s.name === name), LAST = STOPS.length - 1;
const BLOCKS = {start: "scatter", hero: "ring", giant: "tower", card: "tower", cut: "slices", line: "line", break: "line", wake: "wake", apart: "wake", world: "globe", proof: "globe", join: "globe"};

let world, crowd, live = false, wide = true, you, broken, play = {flow: 0, shake: 0, scan: []};
const way = new Way(0, (a, b) => a === 0 || b === 0 ? 2 : STOPS[a].name === STOPS[b].name ? 6.5 : 4.6);
let A = STOPS[0], B = A, k = 0;  // where the page is: between these two stops, the first one first in the page
function place() { const [a, b = a] = way.route; A = STOPS[Math.min(a, b)]; B = STOPS[Math.max(a, b)]; k = b < a ? 1 - way.k : way.k; }
const goal = () => STOPS[way.to].name, across = (f) => lerp(f(A), f(B), smooth(k)), seen = (name) => across((s) => s.name === name ? 1 : 0);
function lights(blocks) { const a = BLOCKS[A.name] === blocks, b = BLOCKS[B.name] === blocks; return a && b ? 1 : a ? clamp(1 - k * 2.5) : b ? clamp(k * 2.5 - 1.5) : 0; }  // those of a scene, out before the blocks leave

// ---- from stop to stop
function go(i, now = calm) {
  i = clamp(i, 1, LAST); if (now) { way.route = [i]; way.k = way.v = 0; } else if (!way.go(i)) return;
  stir(); words();
}
const next = (d) => { if (!way.moving || way.k > 0.45 || way.route[0] === 0 || way.route[0] === way.to + d) go(way.to + d); };  // in the middle of a passage, only the way back
const inner = (d) => { const p = STOPS[way.to].pin; return p.classList.contains("tall") && (d > 0 ? p.scrollTop + p.clientHeight < p.scrollHeight - 2 : p.scrollTop > 1); };  // words taller than the screen scroll first
const mine = () => live && !$("film").open && !(visualViewport?.scale > 1.01), push = pushes(), stopOf = (hash) => !hash || hash === "#top" ? 1 : STOPS.findIndex((s) => s.id && `#${s.id}` === hash);
addEventListener("wheel", (e) => {
  if (!mine() || e.ctrlKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;
  const d = e.deltaY * [1, 30, innerHeight][e.deltaMode], p = push(d, e.timeStamp, !asleep && performance.now() - tick > 120); if (inner(d)) return;
  e.preventDefault(); if (p) next(p);
}, {passive: false});
let touch = null;
addEventListener("touchstart", (e) => { const {clientX: x, clientY: y} = e.touches[0], tool = e.target.closest("input, code"); touch = e.touches.length === 1 && mine() ? {x, y, tool, far: tool ? 50 : 12} : null; }, {passive: true});
addEventListener("touchmove", (e) => {
  if (!touch || touch.inner) return;
  const dx = touch.x - e.touches[0].clientX, dy = touch.y - e.touches[0].clientY; if (inner(dy)) { touch.inner = true; return; }
  if (e.cancelable && !touch.tool) e.preventDefault(); if (!touch.told && Math.abs(dy) > touch.far && Math.abs(dy) > Math.abs(dx) * 1.2) { touch.told = true; next(Math.sign(dy)); }
}, {passive: false});
addEventListener("keydown", (e) => {
  if (!mine() || e.altKey || e.ctrlKey || e.metaKey || e.target.closest("input") || (e.key === " " && e.target.closest("a, button"))) return;
  const d = {ArrowDown: 1, PageDown: 1, " ": e.shiftKey ? -1 : 1, ArrowUp: -1, PageUp: -1, Home: -LAST, End: LAST}[e.key]; if (!d) return;
  e.preventDefault(); if (Math.abs(d) > 1) go(way.to + d); else next(d);
});
addEventListener("click", (e) => { const a = live && e.target.closest?.('a[href^="#"]'), i = a ? stopOf(a.hash) : -1; if (i > 0) go(i); });
addEventListener("hashchange", () => { const i = stopOf(location.hash); if (live && i > 0) go(i); });

// ---- the words: those of the stop come from far away, those that it leaves go past the visitor (style.css moves them)
const rail = STOPS.slice(1).map((s, i) => {
  const b = document.createElement("button"); b.title = (s.name === "line" ? $("stops").children[s.u].querySelector("b") : s.pin.querySelector("h1, h2")).textContent.trim(); b.ariaLabel = b.title;
  if (i && s.name !== STOPS[i].name) b.className = "first"; b.onclick = () => go(s.i); $("rail").append(b); return b;
});
for (const h of document.querySelectorAll("h1, h2")) if (!h.querySelector("output")) {
  const said = h.textContent.trim(), show = document.createElement("span"); let n = 0;
  for (const node of [...h.querySelectorAll("span"), h]) for (const text of [...node.childNodes]) if (text.nodeType === 3 && text.data.trim()) text.replaceWith(...text.data.split(/(\s+)/).filter(Boolean).map((w) => {
    if (!w.trim()) return w; const s = document.createElement("span"); s.className = "w"; s.textContent = w; s.style.setProperty("--n", n++); return s; }));
  show.ariaHidden = "true"; show.append(...h.childNodes); h.append(show, Object.assign(document.createElement("span"), {className: "skip", textContent: said}));  // a screen reader says the whole sentence, not word after word
}
const stops = [...document.querySelectorAll("#stops li")], draw = drawings(CREW, LAYERS);
let since = 0, drawn = 0;
function words() {
  const s = STOPS[way.to];
  for (const o of STOPS.slice(1)) if (o.name !== STOPS[o.i - 1].name) { o.pin.classList.toggle("on", o.pin === s.pin); o.pin.classList.toggle("gone", o.i < s.i && o.pin !== s.pin); }
  rail.forEach((b, i) => { if (i + 1 === s.i) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current"); });
  if (s.name === "line") { stops.forEach((l, i) => l.classList.toggle("on", i === s.u)); since = world.time; drawn = -1; }
  $("word").classList.toggle("told", s.i >= at("line") + N - 1);  // its last word comes with the last machine
  document.documentElement.classList.toggle("first", s.i === 1);
}
function showStop() {  // what the word meets in this machine
  const s = STOPS[way.to]; if (s.name !== "line" || world.time - drawn < 0.045 && drawn >= 0) return;
  drawn = world.time; const c = stops[s.u].querySelector("canvas"), dpr = Math.min(devicePixelRatio || 1, 2), w = c.clientWidth, h = c.clientHeight, g = c.getContext("2d");
  if (c.width !== Math.round(w * dpr)) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); }
  g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h); draw[s.u](g, w, h, calm ? 1.9 : world.time - since + 0.2);
}

// ---- where the camera is at each stop
const spot = [...Array(N).keys()].map((i) => road(i, N)), tall = LAYERS.map((n) => 0.9 + n * RISE);
const base = []; LAYERS.reduce((s, n, i) => (base[i] = s, s + n), 0);
function path(s) {  // the way of a word: up the face of a machine, then over to the next one
  const i = Math.min(N - 1, Math.floor(s)), f = s - i, [x, z] = spot[i];
  if (f < 0.5) return [x, lerp(0.9, tall[i] + 0.4, f * 2), z + 3.15];
  const k = smooth((f - 0.5) * 2), [x2, z2] = spot[i + 1] || [x + 14, z + 6];
  return [lerp(x, x2, k), lerp(tall[i] + 0.4, 0.9, k) + Math.sin(k * Math.PI) * 5, lerp(z, z2, k) + 3.15];
}
const arcs = [...Array(N - 1).keys()].map((i) => [...Array(29).keys()].map((j) => path(i + 0.5 + j / 56)));  // the jumps from machine to machine
const CAMERA = {
  start: () => wide ? {eye: [-44, 34, 116], to: [0, 14, 0], fov: 0.68, shift: [0.42, 0.06]} : {eye: [-40, 40, 160], to: [0, 16, 0], fov: 0.74, shift: [0, 0.44]},
  hero: () => wide ? {eye: [-15, 4.2, 74], to: [0, 21, 0], fov: 0.68, shift: [0.42, 0.06]} : {eye: [-14, 7, 122], to: [0, 23, 0], fov: 0.74, shift: [0, 0.44]},
  giant: () => wide ? {eye: [-12, 2.2, 23], to: [0, 18, 0], fov: 0.95, shift: [0.42, -0.05]} : {eye: [-15, 2, 31.5], to: [0, 18, 0], fov: 0.95, shift: [0.1, 0.24]},  // at its foot
  card: () => wide ? {eye: [-20, 7, 33], to: [0, 12.5, 0], fov: 0.95, shift: [0.4, 0]} : {eye: [-24, 9, 52], to: [0, 14, 0], fov: 0.95, shift: [0, 0.34]},  // far enough to see how little one graphics card holds
  cut: () => wide ? {eye: [-40, 34, 84], to: [0, 24.5, 0], fov: 0.62, shift: [0.3, -0.02]} : {eye: [-46, 38, 112], to: [0, 23, 0], fov: 0.74, shift: [-0.2, 0.26]},
  line: (u) => { const i = Math.floor(u), [x, z] = spot[i].map((v, j) => lerp(v, (spot[i + 1] ?? spot[i])[j], u - i)), d = wide ? 1 : 1.75; return {eye: [x - 10 * d, 11 * d, z + 3.15 + 25 * d], to: [x + 3, 5, z - 1.85], fov: 0.72, shift: wide ? [-0.06, 0.16] : [0, 0.6]}; },
  break: () => wide ? {eye: [0, 19, 67 * Math.max(1, 1.7 * innerHeight / innerWidth)], to: [0, 3.5, 0], fov: 0.8, shift: [0, 0.42], thick: 0.0034} : {eye: [-52, 44, 62], to: [1, 0, -1], fov: 0.74, shift: [0, 0.46], thick: 0.0034},  // on a phone, the line goes away from the visitor
  wake: () => wide ? {eye: [30, 15, 58], to: [0, 16.6, 0], fov: 0.66, shift: [0.42, 0]} : {eye: [34, 22, 96], to: [0, 17, 0], fov: 0.74, shift: [0, 0.42]},
  apart: () => wide ? {eye: [14, 30, 74], to: [0, 16.6, 0], fov: 0.66, shift: [0.2, 0]} : {eye: [20, 36, 110], to: [0, 17, 0], fov: 0.74, shift: [0, 0.3]},  // behind the city
  world: () => wide ? {eye: [0, 25, 60], to: [0, 17, 0], fov: 0.66, shift: [0.52, 0.04]} : {eye: [0, 25, 82], to: [0, 17, 0], fov: 0.72, shift: [0, 0.44]},
  proof: () => wide ? {eye: [0, 25, 40], to: [0, 17, 0], fov: 0.66, shift: [0.62, -0.1]} : {eye: [0, 25, 74], to: [0, 17, 0], fov: 0.72, shift: [0, 0.5]},
  join: () => {  // over the place where the visitor is
    const lat = you ? Math.asin(you.p[1]) : 0.7, far = wide ? 33 : 40, to = [0, 17 + 15 * Math.sin(lat), 15 * Math.cos(lat)];
    return {eye: [0, to[1] + Math.sin(lat * 0.7) * far, to[2] + Math.cos(lat * 0.7) * far], to, fov: 0.66, shift: wide ? [0.5, 0.12] : [0, 0.66]};
  },
};
// between two scenes the camera does not slide, it flies: [how far it leaves the straight way, how much it leans]
const SWOOP = {giant: [[20, 12, -6], 0.2], card: [[-4, 4, 4], -0.05], cut: [[-10, -14, 8], -0.14], line: [[10, -4, -8], 0.18], break: [[0, -8, 6], -0.07], wake: [[-20, -10, -20], -0.2], apart: [[6, 10, 8], 0.08], world: [[10, 22, 20], 0.16], proof: [[-9, 2, 0], -0.08], join: [[9, -3, 0], 0.08]};
function camera() {
  const same = A.name === B.name, e = smooth(k), a = CAMERA[A.name](same ? lerp(A.u, B.u, e) : A.u), b = same ? a : CAMERA[B.name](B.u);
  const c = Object.fromEntries(["eye", "to", "shift"].map((key) => [key, a[key].map((v, j) => lerp(v, b[key][j], e))])), t = calm ? 0 : world.time, shake = calm ? 0 : play.shake;
  const [off, lean] = same || B.i < 2 ? [[0, 0, 0], 0] : B.i - A.i > 1 ? [[0, 8, 14], 0.1] : SWOOP[B.name], mid = same ? 0 : Math.sin(k * Math.PI) ** 2;
  c.eye = c.eye.map((v, j) => v + off[j] * mid * (wide ? 1 : 0.6)); c.eye[0] += Math.sin(t * 0.17) * 1.6 + Math.sin(t * 71) * shake * 0.5;
  c.eye[1] = Math.max(1.4, c.eye[1] + Math.sin(t * 0.23) * 0.5 + Math.sin(t * 93) * shake * 0.4);
  return {...c, roll: lean * mid, fov: lerp(a.fov, b.fov, e) + mid * 0.16, thick: lerp(a.thick ?? 0.0058, b.thick ?? 0.0058, e)};
}
const DARK = (s) => s.name === "start" ? [0, 0, 0] : !wide || s.name === "break" ? [0, 1, 0] : [1, 0, s.name === "line" ? 1 : 0];  // where the words are: left, bottom, right

// ---- light that moves with what the visitor does; the other currents are in streams.js
function comet(s, size, color, a) { for (let i = 0; i < 9; i++) if (s - i * 0.028 > 0) world.spark(path(s - i * 0.028), size * (1 - i * 0.09), color, a * (1 - i / 9) ** 1.6); }
let rest = 0;  // the word goes through the layers of its machine, again and again, until the next push
function lineLights(k, dt) {
  const crowd = seen("break"), s = across((o) => o.name === "line" ? o.u + 0.25 : o.i < at("line") ? 0 : N), glow = Array(N).fill(0), liar = broken.wrongFrom(), lost = (i) => Boolean(broken.down[i]) && !broken.down[i].lies;
  rest = way.moving || goal() !== "line" ? Math.max(0, rest - dt * 8) : Math.min(1, rest + dt * 3);
  arcs.forEach((a, i) => { for (let j = 1; j < a.length; j++) world.wire(a[j - 1], a[j], KIND[CREW[i]], (lost(i) || lost(i + 1) ? 0.1 : 0.75) * k); });
  if (s < N) {
    const up = world.time * 0.55 % 1, i = Math.min(N - 1, Math.floor(s)); glow[i] = s % 1 < 0.56 ? 0.75 : 0.2;
    if (rest < 1) comet(Math.max(0.02, s), 2.3, GOLD, k * (1 - rest)); if (rest) comet(i + 0.02 + up * 0.5, 2.3, GOLD, k * rest * Math.sin(up * Math.PI) ** 0.6);
  }
  if (crowd) for (let i = 0; i < 26; i++) {
    const w = (play.flow + i * N / 26) % N, j = Math.floor(w); if (lost(j)) continue;  // nothing goes through a machine that is lost
    comet(w, i % 5 ? 1.9 : 2.6, liar >= 0 && w > liar + 0.3 ? RED : i % 5 ? IVORY : GOLD, k * crowd * 0.8); if (w % 1 < 0.5) glow[j] = Math.min(0.55, glow[j] + 0.3 * crowd);
  }
  for (let i = 0; i < N; i++) {
    const [x, z] = spot[i], d = broken.down[i];
    world.part[i * 4] = lerp(world.part[i * 4], glow[i], 1 - Math.exp(-dt * 10));
    for (let b = 0; b < 40 * (play.scan[i] ?? 0); b++) world.spark([x, b * 0.75, z], 3.4, IVORY, 0.4 * k);  // the network checks it
    if (lost(i) && d.t < 0.8) for (let j = 0; j < 44; j++) {  // it has just been lost
      const a = d.t / 0.8, g = rnd(j * 3.3 + i) * 6.283, r = 3 + (1 - (1 - a) ** 3) * (5 + 12 * rnd(j * 1.7));
      world.spark([x + Math.cos(g) * r, tall[i] * rnd(j * 5.1) + a * (1 - a) * 16 * rnd(j * 2.2), z + Math.sin(g) * r], 1.7, j % 3 ? KIND[CREW[i]] : IVORY, k * (1 - a));
    }
  }
}

// ---- your machine, on the globe: the time zone of the browser says about where; nothing is sent
async function findYou() {
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone, place = (await (await fetch("zones.json")).json())[zone]; if (!place) return;
  const [lat, lon] = place.slice(0, 2).map((v) => v * Math.PI / 180), p = [Math.cos(lat) * Math.cos(lon), Math.sin(lat), -Math.cos(lat) * Math.sin(lon)];
  const far = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]), others = [];
  for (const q of world.points.slice(0, 2500).sort((a, b) => far(a, p) - far(b, p))) if ([p, ...others].every((o) => far(o, q) > 0.125) && others.push(q) === 6) break;
  const east = [Math.sin(lon), 0, Math.cos(lon)].map((v) => -v), turn = (q) => Math.atan2(q[1] - p[1], q.reduce((s, v, i) => s + (v - p[i]) * east[i], 0)); others.sort((a, b) => turn(a) - turn(b));  // a line that goes round, and does not cross itself
  you = {p, others, turn: Math.atan2(-p[0], p[2])};
  $("city").textContent = place[2] ?? zone.split("/").at(-1).replaceAll("_", " "); $("near").hidden = false; measure();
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
const breaking = () => Boolean(world) && mine() && goal() === "break" && (!way.moving || way.k > 0.6);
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
  awake = k === 1; stir();
  world?.fill(floors(awake ? share(model, crew) : holds), awake);
  $("held").replaceChildren(...crew.map((m, i) => { const s = document.createElement("i"); s.className = m; s.style.flexGrow = holds[i]; return s; }), Object.assign(document.createElement("i"), {style: `flex-grow:${model.layers * (1 - k)}`}));
  document.querySelectorAll("[data-add]").forEach((b) => { const n = fits(model, b.dataset.add); b.disabled = awake || !n; b.querySelector("span").textContent = n ? `+${plural(n, "layer")}` : "too small"; });
  $("fill").hidden = awake; $("again").hidden = !crew.length;
  $("woken").innerHTML = awake ? `<b>Awake.</b> ${crew.length} machines hold ${model.name}. None could alone. <a href="/simulation/#${Object.keys(MODELS).find((k) => MODELS[k] === model)}">See how fast it answers</a>`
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
$("fill").onclick = () => { stop(); filling = setInterval(() => { const r = Math.random(), kind = r < 0.16 ? "studio" : r < 0.55 ? "gpu" : r < 0.75 ? "mini" : "gaming"; if (fits(model, kind)) add(kind); }, 150); };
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
}

// ---- thousands of machines
const range = $("many-machines"), short = (v) => { const p = 10 ** Math.max(0, Math.floor(Math.log10(v)) - 2); return Math.round(v / p) * p; };
const large = (v) => v >= 1e9 ? `${short(v / 1e8) / 10 >= 10 ? Math.round(v / 1e9) : (v / 1e9).toFixed(1)} billion` : `${Math.round(v / 1e6)} million`;
function showNetwork() {
  const n = short(10 ** range.value), r = network(model, n);
  $("machines").textContent = n.toLocaleString("en"); $("which").textContent = model.name;
  $("tokens").textContent = large(r.all * 86400); $("people").textContent = short(r.people).toLocaleString("en"); $("copies").textContent = r.lines.toLocaleString("en");
  range.style.setProperty("--v", `${(range.value - range.min) / (range.max - range.min) * 100}%`);
  range.setAttribute("aria-valuetext", `${n.toLocaleString("en")} machines`);
}
let touched = calm, grown = 0;
range.addEventListener("input", () => { touched = true; stir(); showNetwork(); });
function grow(dt) {  // the first time, the network grows by itself
  if (touched || goal() !== "world" || (way.moving && way.k < 0.6)) return;
  stir(); grown = Math.min(1, grown + dt / 2.4); range.value = lerp(2, 4, smooth(grown)); showNetwork(); touched = grown === 1;
}

// ---- names in the world: the machines on their part of the model, one graphics card, you
const label = (text, name = "") => { const s = document.createElement("span"); s.className = name; s.textContent = text; $("labels").append(s); return {s, wide: s.offsetWidth, on: true}; };
const tags = CREW.map((m) => label(MACHINES[m].name)), oneCard = label("One 96 GB graphics card", "gold"), here = label("You", "gold");
function labels() {
  const put = (l, k, p, x, y) => { const q = k > 0.01 && world.project(p()); if (!q && !l.on) return; l.on = Boolean(q); l.s.style.opacity = q ? k : 0; if (q) l.s.style.transform = `translate(${Math.min(q[0] + x, innerWidth - l.wide - 10)}px, ${q[1] + y}px)`; };
  tags.forEach((l, i) => put(l, clamp(seen("cut") * 3 - 2), () => [5.4, (base[i] + LAYERS[i] / 2) * RISE + i * 2.3, 3], 14, -8));
  put(oneCard, clamp(seen("card") * 3 - 2), () => wide ? [4.4, 2.5 * RISE, 4.4] : [-4.2, 5 * RISE, 4.2], wide ? 16 : 6, wide ? -12 : -26);
  put(here, you ? clamp(seen("join") * 3 - 2) : 0, () => world.spun(you.p, world.R * 1.01), 14, -34);
}

// ---- the film
$("film").addEventListener("click", (e) => { if (e.target === $("film")) $("film").close(); });
$("film").addEventListener("close", () => { $("movie").pause(); stir(); });
for (const a of document.querySelectorAll("[data-film]")) a.onclick = (e) => {
  e.preventDefault(); const v = $("movie"); v.src ||= innerWidth < 800 ? "blin-phone.mp4" : "blin.mp4"; $("film").showModal(); v.play().catch(() => {});
};

// ---- the chain, live
let asked = false;
function listen() {
  if (asked) return;
  asked = true;
  follow((block, ago) => {
    const m = Math.round(ago / 60); $("block").textContent = block.toLocaleString("en");
    $("pay").textContent = m < 120 ? `The pay was last written ${m < 2 ? "a moment" : `${m} minutes`} ago.` : "";
    $("chain").hidden = $("alive").hidden = false; $("alive").querySelector("span").textContent = `block ${block.toLocaleString("en")}`;
  });
}

// ---- install
$("copy").onclick = async () => {
  try { await navigator.clipboard.writeText($("command").textContent); $("copy").textContent = "Copied"; }
  catch { getSelection().selectAllChildren($("command")); $("copy").textContent = "Selected"; }  // no right to the clipboard
  setTimeout(() => { $("copy").textContent = "Copy"; }, 2000);
};

// ---- one loop: at full speed when something moves, at half speed while the visitor reads, and asleep once he has gone
let last = 0, tick = 0, lively = 0, asleep = true, late = 0, better = 0, rush = 0;
function stir(s = calm ? 0.5 : 6) { lively = Math.max(lively, performance.now() + s * 1000); if (asleep && live) { asleep = false; requestAnimationFrame(frame); } }
for (const e of ["pointermove", "pointerdown", "touchstart", "keydown", "focusin"]) addEventListener(e, () => stir(), {passive: true});
function frame(now) {
  const quick = way.moving || now < lively, gap = now - tick; tick = now;
  if (!live || (!quick && now > lively + (calm ? 0 : 90000))) { asleep = true; return; }
  requestAnimationFrame(frame);
  if ($("film").open || now - last < (quick ? 12 : 29)) return;
  // a graphics card that cannot follow gets fewer pixels at once, and gets them back when it can
  if (quick && gap < 200) late = lerp(late, gap > 24 ? 1 : 0, 0.07);
  if (late > 0.5 && world.sharp > 0.65) { world.sharp *= 0.8; late = 0; better = now + 15000; } else if (way.moving && late < 0.02 && world.sharp < 1 && now > better) { world.sharp = Math.min(1, world.sharp / 0.8); better = now + 15000; }
  const dt = Math.min(0.05, (now - last) / 1000), ease = (v, to, speed) => lerp(v, to, 1 - Math.exp(-dt * speed)); last = now;
  way.step(dt); place(); grow(dt); listen(); play = broken.step(dt, breaking()); if (play.shake || broken.down.some(Boolean)) stir();
  const from = BLOCKS[A.name], to = BLOCKS[B.name], home = you ? seen("join") : 0, turn = home && ((you.turn - world.turn) % 6.2832 + 9.4248) % 6.2832 - 3.1416;
  rush = calm || from === to ? 0 : ease(rush, clamp(Math.abs(way.v) / 2.4) * Math.sin(k * Math.PI) * 0.8, 14);
  world.time += calm ? 0 : dt; world.fade = calm ? 1 : Math.min(1, world.fade + dt * 1.2);
  world.lit = ease(world.lit, goal() === "join" ? 0.16 : goal() === "proof" ? 0.8 : clamp((range.value - 1.6) / 3.4, 0.03, 1) ** 1.6, calm ? 99 : 3.7);
  world.turn += calm ? turn * home : dt * 0.07 * (1 - home) + turn * home * (1 - Math.exp(-dt * 5));  // the globe shows where you are
  world.warm = ease(world.warm, goal() === "wake" ? (awake ? 2.2 : 0.5) : 1, 3);
  world.sparks.length = world.wires.length = 0;
  const onRing = lights("ring"), onLine = lights("line"), onWake = lights("wake"), onGlobe = lights("globe"), ball = from === "globe" ? 1 : to === "globe" ? smooth(clamp(k * 1.6 - 0.5)) : 0, cam = camera();
  if (onLine) lineLights(onLine, dt); if (onWake) wakeLights(onWake); if (onGlobe * home) yourLights(onGlobe * home); for (const m of MOUTHS) if (onRing) world.spark(m, 5, GOLD, 0.35 * onRing);
  const town = seen("apart"), duel = $("together").querySelector(".duel"), split = duel.lastElementChild.offsetLeft; $("town").style.opacity = town;
  if (town) { if (!crowd.on) { crowd.on = true; crowd.set(10000, 30, [0.96 * 19 / 165, 0.96], true, [19000, 165000]); } crowd.draw(world.time, calm ? 1 : dt, split, innerHeight * 0.54, duel.offsetTop + duel.offsetHeight + 8); } else crowd.on = false;  // DeepSeek V4 Pro: 30 people on a line
  if (town < 1) world.draw({from, to, k, cam, tint: onLine, floor: 1 - ball, ball, lift: from === to ? 0 : to === "slices" ? 2 : 9, order: from === "scatter" || to === "slices" || to === "globe" ? -1 : 1, card: seen("card"), rush, thick: lerp(cam.thick, 0.001, ball),
    dim: [0, 1, 2].map((i) => across((s) => DARK(s)[i])), flows: [["streams", onRing], ["current", onRing], ["town", Math.max(lights("tower"), awake ? onWake : 0)], ["links", onGlobe, clamp(world.lit * 1.2)]]});
  document.body.classList.toggle("game", breaking()); labels(); showStop();
}
function measure() {
  wide = innerWidth > 800 && innerWidth > innerHeight; stir();
  for (const s of STOPS.slice(1)) s.pin.classList.toggle("tall", live && s.pin.scrollHeight > s.pin.clientHeight + 2);
}
addEventListener("resize", measure);

showCrew(); showNetwork();
try {
  const cities = await (await fetch("cities.json")).json(), small = innerWidth < 800;
  world = new World($("world"), {parts: LAYERS, kinds: CREW, cities, small});
  crowd = city($("town"), calm); streams(world, small); broken = game({world, kinds: CREW, boxes, open: breaking, calm});
  live = true; document.documentElement.classList.add("live"); if (!touched) { range.value = 2; showNetwork(); }
  $("world").addEventListener("webglcontextlost", still);
  const hash = stopOf(location.hash); go(hash > 0 ? hash : 1, calm || hash > 1); measure(); showCrew(); findYou().catch(() => {});
  setTimeout(() => live && world.earth(), 2500);  // the maps of the globe, before they are needed
  window.blin = {world, boxes, go, stops: STOPS, way};  // for the pictures of the page
} catch (e) { console.warn(e); still(); }
function still() { live = false; document.documentElement.classList.remove("live"); document.documentElement.classList.add("still"); }  // no 3D: the words one after the other, over a picture
