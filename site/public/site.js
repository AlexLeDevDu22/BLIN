"use strict";
// The glass comes from the film (kit.js: Glass, C, rgb, seg, near...). The simulator reads networks.json, computed
// beforehand by scripts/site_data.py: nothing is computed here but straight lines between its points.

const $ = (s) => document.querySelector(s), $$ = (s) => [...document.querySelectorAll(s)];
const CALM = matchMedia("(prefers-reduced-motion: reduce)").matches, NARROW = matchMedia("(max-width: 860px)");
const LINE = [["phone", 13], ["raspberry-pi", 1], ["laptop", 10]], PITCH = 62;

// calls draw(seconds) at each frame while the element is on screen
function onScreen(el, draw) {
  let id = 0;
  const start = performance.now(), step = (now) => { draw((now - start) / 1000); id = requestAnimationFrame(step); };
  new IntersectionObserver(([e]) => { cancelAnimationFrame(id); if (e.isIntersecting) id = requestAnimationFrame(step); }).observe(el);
}

// ---- the first screen: one model that opens into three devices
function hero() {
  const g = new Glass($("#hero")), labels = $$("#shares li"), first = [0, 13, 14], of = (i) => i < 13 ? 0 : i < 14 ? 1 : 2;
  const draw = (t) => {
    const open = seg(t, 0.7, 1.5, E.io), gap = 215 * open, x = (i) => (i - 11.5) * PITCH + (of(i) - 1) * gap;
    const gates = [x(0) - 150, (x(12) + x(13)) / 2, (x(13) + x(14)) / 2, x(23) + 165], sparks = [];
    for (let s = Math.floor(t / 1.1) * 1.1; s > t - 3.4; s -= 1.1) if (s > 2) {
      const k = (t - s) / 3.4;
      sparks.push({x: lerp(gates[0] - 500, gates[3] + 500, k), c: WHITE, size: 150, tail: 190, a: clamp(k * 8) * clamp((1 - k) * 8)});
    }
    const plates = [...Array(24).keys()].map((i) => ({x: x(i), h: 330, w: 240, c: rgb(C[LINE[of(i)][0]]), a: clamp(t * 2)}));
    gates.forEach((gx, i) => { const k = seg(t, 1.7 + i * 0.12, 0.5, E.soft); plates.push({x: gx, y: (1 - k) * 260, h: 430, w: 320, c: GOLD, gate: true, a: k}); });
    plates.forEach((p) => p.lit = near(p, sparks, p.gate ? 60 : 70));
    const box = g.el.getBoundingClientRect(), home = $(".hero").getBoundingClientRect(), k = box.width / W;
    const small = NARROW.matches, fit = Math.min(1, home.width / box.width / 0.87), cam = small ? {f: 2200, yaw: 0.8, pitch: 0.16, dist: 3750, cx: 1000, cy: 480}
      : {f: 2200, yaw: 0.62 - 0.14 * seg(t, 0, 3, E.io), pitch: 0.13, dist: 3200 / fit, cx: 960 + 25 * fit, cy: 705};
    g.draw(cam, plates, sparks, {floor: -185});
    labels.forEach((li, j) => {
      const [px, py] = g.project(cam, (x(first[j]) + x(first[j] + LINE[j][1] - 1)) / 2, -185, 120);
      li.style.opacity = small ? 1 : seg(t, 2 + j * 0.15, 0.6);
      if (!small) Object.assign(li.style, {left: `${box.left - home.left + px * k}px`, top: `${box.top - home.top + py * k + 26}px`});
    });
  };
  CALM ? (draw(3.4), addEventListener("resize", () => draw(3.4))) : onScreen($(".scene"), draw);
}

// ---- three still pictures of the same glass
const STILLS = {
  cut: [{yaw: 0.62, pitch: 0.2, dist: 2500, f: 2200, cy: 560}, [...Array(24).keys()].map((i) => [(i - 11.5) * 66 + (i < 11 ? -110 : 110), i < 11 ? "gaming-pc" : "laptop", i < 11 ? 60 : -60]), []],
  relay: [{yaw: 0.5, pitch: 0.14, dist: 1750, f: 2200, cy: 560}, [...[-5, -4, -3, -2].map((i) => [i * 92 - 60, "phone", 0]), ...[2, 3, 4, 5].map((i) => [i * 92 + 60, "tablet", 0])], [[0, 0.75]]],
  check: [{yaw: 0.46, pitch: 0.14, dist: 1500, f: 2200, cy: 560}, [[-330, "raspberry-pi", 0], [-230, "raspberry-pi", 0], [-130, "raspberry-pi", 0]], [[250, 1]]],
};
function still(el) {
  const [cam, layers, gates] = STILLS[el.dataset.still], g = new Glass(el);
  const sparks = gates.length ? [{x: gates[0][0] - 60, c: WHITE, size: 170, tail: 260}] : [];
  const plates = layers.map(([x, c, y]) => ({x, y, h: 330, w: 240, c: rgb(C[c])}));
  plates.forEach((p) => p.lit = near(p, sparks, 240) * 0.8);
  gates.forEach(([x, lit]) => plates.push({x, h: 430, w: 320, c: GOLD, gate: true, lit}));
  g.draw(cam, plates, sparks, {floor: -230});
}

// ---- the simulator
const NAMES = {laptop: ["Laptop", "laptops"], phone: ["Phone", "phones"], "raspberry-pi": ["Raspberry Pi", "Raspberry Pis"], "gaming-pc": ["Gaming PC", "gaming PCs"],
  tablet: ["Tablet", "tablets"], "pi-zero": ["Pi Zero", "Pi Zeros"], "old-pc": ["Old PC", "old PCs"]};
const NETS = {
  home: ["At home", "A MacBook Air, an iPhone and a Raspberry Pi 5: the three devices of our testnet line."],
  bench: ["Our test network", "Six different devices. The only one of these networks that we have also measured with the real model."],
  pis: ["A Raspberry Pi club", "Twelve Raspberry Pi 5, each in its own home."],
  school: ["A school", "Thirty laptops, each three times slower than a new MacBook Air."],
  street: ["A street", "A hundred devices of all kinds, half of them phones. The fastest hold this small model alone."],
  region: ["A region", "488 devices around one relay. Above 500, another region opens. The fastest hold this small model alone."],
};
const READING = 5.3;  // tokens per second: 238 words per minute, 0.75 word per token
const state = {net: "bench", mode: "now", users: 1};
let DATA;
const color = (kind) => C[kind] || "#8C9BB3";
const kindOf = (name) => name.replace(/-?\d+$/, "");
const round = (v) => v >= 100 ? Math.round(v).toLocaleString("en") : v.toFixed(1);
function at(points, users, key) {
  const i = points.findIndex((p) => p.users >= users), [a, b] = i < 0 ? points.slice(-2) : [points[Math.max(i, 1) - 1], points[Math.max(i, 1)]];
  return lerp(a[key], b[key], clamp((users - a.users) / (b.users - a.users)));
}
const big = (v) => v >= 1e9 ? `${(v / 1e9).toFixed(1)} billion` : `${v >= 1e7 ? Math.round(v / 1e6) : (v / 1e6).toFixed(1)} million`;

function drawLines(net) {
  const lines = [...net.lines].sort((a, b) => a.length - b.length), strips = $("#strips");
  strips.className = `strips ${lines.length > 20 ? "many" : lines.length > 3 ? "some" : ""}`;
  strips.replaceChildren(...lines.map((line) => {
    const el = document.createElement("div");
    el.className = "strip";
    el.innerHTML = line.map(([name, a, b]) => `<div class="part" style="--n:${b - a};--c:${color(kindOf(name))}"><div class="cells">${"<i></i>".repeat(b - a)}</div><small><b>${NAMES[kindOf(name)][0]}</b><br>${b - a} layer${b - a > 1 ? "s" : ""}</small></div>`).join("");
    return el;
  }));
  $("#legend").innerHTML = Object.entries(net.kinds).sort((a, b) => b[1] - a[1]).map(([k, n]) => `<li style="--c:${color(k)}">${n} ${n > 1 ? NAMES[k][1] : NAMES[k][0]}</li>`).join("")
    + `<li style="--c:transparent;margin-left:-19px">${net.line_count > 1 ? `${net.line_count} lines, each with the whole model` : "One line, with the whole model"}${net.line_count > lines.length ? `. ${lines.length} of them are drawn` : ""}</li>`;
}
function drawSparks(net) {  // as many lights as questions on a line, up to five
  const strips = $$("#strips .strip"), share = state.users / net.places, busy = Math.max(1, Math.ceil(share * strips.length));
  const each = Math.min(5, Math.ceil(state.users / Math.max(1, Math.ceil(share * net.line_count)) / 3)), pace = state.mode === "now" ? 2.4 : 4.8;
  strips.forEach((el, i) => {
    el.classList.toggle("idle", i >= busy);
    const n = i < busy ? each : 0, now = el.querySelectorAll(".spark");
    if (now.length === n && el.dataset.pace === `${pace}`) return;
    now.forEach((s) => s.remove());
    el.dataset.pace = pace;
    for (let k = 0; k < n; k++) { const s = document.createElement("div"); s.className = "spark"; s.style.setProperty("--d", `${pace}s`); s.style.setProperty("--w", `${-pace * (k / n + noise(i))}s`); el.append(s); }
  });
}

function chart(el, net, key) {
  const w = el.clientWidth, h = el.clientHeight, L = 46, R = 14, T = 12, B = 34, all = [...net.now, ...net.before];
  const top = Math.max(...all.map((p) => p[key])), unit = 10 ** Math.floor(Math.log10(top)), step = [0.2, 0.5, 1, 2].map((k) => k * unit).find((s) => top / s <= 5) || 5 * unit;
  const most = Math.ceil(top / step) * step, x = (u) => L + Math.min((u - 1) / (net.places - 1), 1) * (w - L - R), y = (v) => h - B - v / most * (h - B - T);
  const ticks = [...Array(Math.round(most / step) + 1).keys()].map((i) => i * step), path = (p) => p.map((q, i) => `${i ? "L" : "M"}${x(q.users).toFixed(1)} ${y(q[key]).toFixed(1)}`).join("");
  const u = state.users, dot = (mode) => `<circle cx="${x(u)}" cy="${y(at(net[mode], u, key))}" r="6" style="fill:var(--${mode === "now" ? "gold" : "before"})"/>`;
  el.previousElementSibling.querySelectorAll("b").forEach((b, i) => b.textContent = round(at(net[i ? "before" : "now"], u, key)));
  el.innerHTML = `<svg width="${w}" height="${h}" role="img" aria-label="${key === "each" ? "Speed for each person" : "Speed of the whole network"}: ${round(at(net.now, u, key))} tokens per second today, ${round(at(net.before, u, key))} before our optimizations, with ${u} people">`
    + ticks.map((v) => `<line class="grid" x1="${L}" x2="${w - R}" y1="${y(v)}" y2="${y(v)}"/><text x="${L - 10}" y="${y(v) + 5}" text-anchor="end">${v >= 1000 ? `${+(v / 1000).toFixed(1)}k` : +v.toFixed(1)}</text>`).join("")
    + `<line class="here" x1="${x(u)}" x2="${x(u)}" y1="${T}" y2="${h - B}"/><path class="before" d="${path(net.before)}"/><path class="now" d="${path(net.now)}"/>${dot("before")}${dot("now")}`
    + `<text x="${L}" y="${h - 8}">1 person</text><text x="${w - R}" y="${h - 8}" text-anchor="end">${net.places.toLocaleString("en")} people at once</text></svg>`;
}

function show(fresh) {
  const net = DATA[state.net], points = net[state.mode], u = state.users, each = at(points, u, "each"), total = at(points, u, "all"), first = at(points, u, "first_ms");
  if (fresh) {
    [$("#net-title").textContent, $("#net-text").textContent] = NETS[state.net];
    $$("[data-net]").forEach((b) => check(b, b.dataset.net === state.net));
    drawLines(net);
    $("#bigger").innerHTML = net.bigger.map((m) => `<li class="${m.copies ? "" : "no"}"><b>${m.model}</b><div class="fill" style="--v:${clamp(1 - m.missing_gb / m.gb)}"></div>`
      + (m.copies ? `<strong>${m.copies > 1 ? `Yes, ${m.copies} times` : "Yes"}</strong>${m.gb} GB, held by ${m.line} devices. About ${m.tok_s} tokens per second for one person.` : `<strong>Not yet</strong>${m.gb} GB: ${Math.ceil(m.missing_gb)} GB are missing.`) + "</li>").join("");
    const [now, before] = [net.now, net.before].map((p) => [round(p[0].each), round(p.at(-1).all)]);
    $("#net-check").textContent = state.net === "bench"
      ? `Checked against the real model: one person gets ${now[0]} tokens per second here, 27.0 were measured. With every place taken, the network makes ${now[1]}, 147 were measured. Before our optimizations: ${before[0]} and ${before[1]}, measured at 14.3 and 72.`
      : "This network has not run for real. On our test network, which has, the same estimate is within 3 % of the measure for one person, and 10 % above it with every place taken.";
  }
  $$("[data-mode]").forEach((b) => check(b, b.dataset.mode === state.mode));
  $("#users-out").textContent = u.toLocaleString("en");
  $("#o-each").textContent = $("#reader-speed").textContent = round(each);
  $("#o-all").textContent = round(total);
  $("#o-reading").textContent = `${(each / READING).toFixed(1)} times your reading speed`;
  $("#o-first").textContent = first >= 1000 ? `${(first / 1000).toFixed(1)} s` : `${(first / 1000).toFixed(2)} s`;
  $("#o-day").textContent = big(total * 86400);
  $("#o-novels").textContent = `tokens, as many words as ${Math.round(total * 86400 * 0.75 / 90000).toLocaleString("en")} novels`;
  drawSparks(net);
  chart($("#chart-each"), net, "each");
  chart($("#chart-all"), net, "all");
}
function check(b, on) { b.setAttribute("aria-checked", on); b.tabIndex = on ? 0 : -1; }
function setUsers(share) {
  state.users = Math.round(lerp(1, DATA[state.net].places, clamp(share)));
  $("#users").value = share * 1000;
  $("#users").setAttribute("aria-valuetext", `${state.users} people`);
}

function simulator() {
  const share = () => $("#users").value / 1000;
  const pick = (b) => { if (b.dataset.net) { state.net = b.dataset.net; setUsers(share()); } else state.mode = b.dataset.mode; show(!!b.dataset.net); };
  for (const group of $$("#sim [role=radiogroup]")) {
    const all = [...group.children];
    group.addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) pick(b); });
    group.addEventListener("keydown", (e) => {
      const d = {ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1}[e.key], b = d && all[(all.indexOf(document.activeElement) + d + all.length) % all.length];
      if (b) { e.preventDefault(); b.focus(); pick(b); }
    });
  }
  $("#users").addEventListener("input", () => { setUsers(share()); show(); });
  for (const el of $$(".chart")) {  // the charts move the slider
    const move = (e) => { const r = el.getBoundingClientRect(); setUsers((e.clientX - r.left - 46) / (r.width - 60)); show(); };
    el.addEventListener("pointermove", (e) => { if (e.pointerType === "mouse" || e.buttons) move(e); });
    el.addEventListener("pointerdown", move);
  }
  new ResizeObserver(() => show()).observe($(".charts"));
  setUsers(0.25);
  show(true);
  // an answer the network really gave, played at the estimated speed
  const el = $("#answer"), text = el.textContent, perToken = +el.dataset.perToken, said = document.createElement("span"), rest = document.createElement("span");
  if (CALM) return;
  let shown = 0, last = 0, wait = 0;
  said.className = "live"; rest.style.visibility = "hidden";
  el.replaceChildren(said, rest);
  onScreen(el, (t) => {
    const net = DATA[state.net], dt = Math.min(t - last, 0.1), before = shown | 0;
    last = t;
    if (wait > 0) { if ((wait -= dt) <= 0) shown = 0; return; }
    shown += dt * at(net[state.mode], state.users, "each") * perToken;
    if (shown >= text.length) wait = 1.6;
    if ((shown | 0) !== before) [said.textContent, rest.textContent] = [text.slice(0, shown), text.slice(shown)];
  });
}

hero();
$$(".still").forEach(still);
fetch("networks.json").then((r) => r.json()).then((d) => { DATA = d; simulator(); });
