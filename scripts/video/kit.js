"use strict";
// The tools of the film: time, words that move, the model as glass in 3D, and footage with a camera.
// Everything is drawn from the time alone, so that build.py can render each frame exactly, in any order.

const W = 1920, H = 1080;
const C = {"gaming-pc": "#4FC3F7", laptop: "#FF9A5A", "raspberry-pi": "#A98BF5", phone: "#6CCB6A", tablet: "#F07FB0", "pi-zero": "#5C82F5",
  cheater: "#2FC4AE", gold: "#EDBE4F", ivory: "#F4EBDA", grey: "#8FA3BD", red: "#FF6363", white: "#FFFFFF"};  // as on the dashboard
const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const css = (c, a = 1) => `rgba(${c.map((v) => v | 0)},${a})`;
const mix = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const lerp = (a, b, k) => a + (b - a) * k;
const E = {lin: (t) => t, out: (t) => t >= 1 ? 1 : 1 - 2 ** (-10 * t), soft: (t) => 1 - (1 - t) ** 3, in: (t) => t ** 3,
  io: (t) => t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2, back: (t) => 1 + 2.4 * (t - 1) ** 3 + 1.4 * (t - 1) ** 2};
const seg = (t, at, d, ease = E.out) => ease(clamp((t - at) / d));  // 0 before `at`, 1 after `at + d`
const hold = (t, at, out, d = 0.4) => seg(t, at, d) * (1 - seg(t, out, d, E.io));
function keys(list, t, ease = E.io) {  // [[time, value or array], ...]
  let i = list.findIndex((k) => k[0] > t);
  if (i === 0) return list[0][1];
  if (i < 0) return list[list.length - 1][1];
  const [a, b] = [list[i - 1], list[i]], k = (b[2] || ease)((t - a[0]) / (b[0] - a[0]));
  return Array.isArray(a[1]) ? a[1].map((v, j) => lerp(v, b[1][j], k)) : lerp(a[1], b[1], k);
}
const noise = (n) => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };  // 0..1, always the same
function add(parent, tag, cls = "", html = "", style = {}) {
  const el = document.createElementNS(tag === "svg" ? "http://www.w3.org/2000/svg" : "http://www.w3.org/1999/xhtml", tag);
  el.setAttribute("class", cls); el.innerHTML = html;
  for (const [k, v] of Object.entries(style)) k.startsWith("--") ? el.style.setProperty(k, v) : el.style[k] = typeof v === "number" ? `${v}px` : v;
  parent.append(el);
  return el;
}

// ---- words: every word arrives on its own
class Words {
  // kind: up (from behind a line), slam (from the viewer), type (letter by letter). tint: {word: colour}
  constructor(parent, text, {x = 120, y = 400, w = 1680, size = 100, at = 0, out = 1e9, step = 0.07, dur = 0.55, kind = "up", align = "left", color, body = false, tint = {}, lh}) {
    Object.assign(this, {at, out, step, dur, kind, body});
    this.el = add(parent, "div", `t${body ? " b" : ""}`, "", {left: x, top: y, width: w, fontSize: size, textAlign: align, ...(color && {color}), ...(lh && {lineHeight: lh})});
    this.parts = [];
    for (const line of text.split("\n")) {
      const row = add(this.el, "div");
      for (const [i, word] of line.split(" ").entries()) {
        if (i) row.append(" ");
        const units = kind === "type" ? [...word] : [word];
        const box = add(row, "span", "w"), c = tint[word.replace(/[.,?!:]/g, "")];
        for (const u of units) { const el = add(box, "i", "", "", c ? {color: c} : {}); el.textContent = u; this.parts.push(el); }
        if (kind === "slam") box.style.overflow = "visible";
      }
    }
  }
  draw(t) {
    const on = t >= this.at && t < this.out + 0.6;
    this.el.style.visibility = on ? "" : "hidden";
    if (!on) return;
    this.parts.forEach((el, i) => {
      const k = seg(t, this.at + i * this.step, this.dur), o = seg(t, this.out + i * 0.015, 0.28, E.in);
      if (this.kind === "type") el.style.opacity = t >= this.at + i * this.step ? 1 - o : 0;
      else if (this.kind === "slam") {
        el.style.opacity = clamp(k * 1.6) * (1 - o); el.style.transform = `scale(${1 + (1 - k) * 1.3 + o * 0.12})`;
        el.style.filter = k < 0.98 || o > 0 ? `blur(${(1 - k) * 22 + o * 14}px)` : "";
      } else if (this.body) {  // small text fades: without a mask, it would cross what is above it
        el.style.opacity = clamp(k * 1.5) * (1 - o); el.style.transform = `translateY(${(1 - k) * 60}%)`;
      } else el.style.transform = `translateY(${(1 - k) * 118 - o * 118}%) rotate(${(1 - k) * 5}deg)`;
    });
  }
}

const GLYPHS = {  // the line drawings of the dashboard
  laptop: "M-7 -6h14v9h-14z M-9.5 5.5h19",
  phone: "M-4.5 -8h9a1.5 1.5 0 0 1 1.5 1.5v13a1.5 1.5 0 0 1-1.5 1.5h-9a1.5 1.5 0 0 1-1.5-1.5v-13a1.5 1.5 0 0 1 1.5-1.5z M-1 5.5h2",
  tablet: "M-6.5 -8h13a1.5 1.5 0 0 1 1.5 1.5v13a1.5 1.5 0 0 1-1.5 1.5h-13a1.5 1.5 0 0 1-1.5-1.5v-13a1.5 1.5 0 0 1 1.5-1.5z M-1 5.5h2",
  "raspberry-pi": "M-8.5 -6h17v12h-17z M-3 -2.5h6v5h-6z M-6.5 -8.5v2.5 M-3.5 -8.5v2.5 M-0.5 -8.5v2.5 M2.5 -8.5v2.5 M5.5 -8.5v2.5",
  "gaming-pc": "M-8.5 -7h17v11h-17z M0 4v3.5 M-4.5 7.5h9",
  cheater: "M-6 -6h12v12h-12z M-2.5 -2.5h5v5h-5z M-3 -9v3 M3 -9v3 M-3 6v3 M3 6v3 M-9 -3h3 M-9 3h3 M6 -3h3 M6 3h3",
};
GLYPHS["pi-zero"] = GLYPHS["raspberry-pi"];
class Icon {
  constructor(parent, name, x, y, size, width = 1.1) {
    Object.assign(this, {x, y, size});
    this.el = add(parent, "svg", "icon", `<path d="${GLYPHS[name]}" pathLength="100" stroke-width="${width}" stroke-dasharray="100"/>`, {"--c": C[name]});
    this.el.setAttribute("viewBox", "-12 -12 24 24");
    this.path = this.el.firstChild;
  }
  // drawn: how much of the line is traced, 0..1
  draw({drawn = 1, a = 1, x = this.x, y = this.y, s = 1, rot = 0}) {
    const d = this.size * s;
    Object.assign(this.el.style, {opacity: a, left: `${x - d / 2}px`, top: `${y - d / 2}px`, width: `${d}px`, height: `${d}px`, transform: `rotate(${rot}deg)`});
    this.path.style.strokeDashoffset = 100 * (1 - drawn);
  }
}

// ---- the model as glass, in 3D: x along the line, y up, z towards the viewer
const sprites = new Map();
function glow(c) {
  const key = c.map((v) => v | 0).join();
  if (!sprites.has(key)) {
    const s = document.createElement("canvas"), g = s.getContext("2d"); s.width = s.height = 256;
    const r = g.createRadialGradient(128, 128, 0, 128, 128, 128);
    r.addColorStop(0, css(mix(c, [255, 255, 255], 0.75), 1)); r.addColorStop(0.12, css(mix(c, [255, 255, 255], 0.4), 0.85)); r.addColorStop(0.35, css(c, 0.25)); r.addColorStop(1, css(c, 0));
    g.fillStyle = r; g.fillRect(0, 0, 256, 256);
    sprites.set(key, s);
  }
  return sprites.get(key);
}
class Glass {
  constructor(parent) { const c = add(parent, "canvas"); c.width = W; c.height = H; this.g = c.getContext("2d"); this.el = c; }
  // cam: {yaw, pitch, dist, x, y, z (looked at), cx, cy (where that point is on screen), f}
  project(cam, x, y, z) {
    const cy = Math.cos(cam.yaw), sy = Math.sin(cam.yaw), cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch);
    const X = x - (cam.x || 0), Y = y - (cam.y || 0), Z = z - (cam.z || 0);
    const a = X * cy + Z * sy, b = -X * sy + Z * cy, u = Y * cp - b * sp, v = Y * sp + b * cp;
    const s = (cam.f || 1500) / Math.max(cam.dist - v, 40);
    return [(cam.cx ?? W / 2) + a * s, (cam.cy ?? H / 2) - u * s, s, v];
  }
  // plates: {x, y, z, h, w, th, c, a, lit, gate}; sparks: {x, y, z, c, size, a, tail}
  draw(cam, plates, sparks = [], {floor = null, clear = true} = {}) {
    const g = this.g;
    if (clear) g.clearRect(0, 0, W, H);
    const items = [...plates.filter((p) => (p.a ?? 1) > 0.01).map((p) => [this.project(cam, p.x, p.y || 0, p.z || 0)[3], p, 0]),
      ...sparks.filter((s) => (s.a ?? 1) > 0.01).map((s) => [this.project(cam, s.x, s.y || 0, s.z || 0)[3], s, 1])].sort((a, b) => a[0] - b[0]);
    if (floor != null) for (const [, p, light] of items) if (!light) this.plate(cam, p, floor);
    for (const [, p, light] of items) light ? this.spark(cam, p) : this.plate(cam, p);
  }
  plate(cam, p, floor = null) {
    const g = this.g, a = (p.a ?? 1) * (floor == null ? 1 : 0.2), c = p.c, lit = p.lit || 0, h = p.h / 2, w = p.w / 2, y = p.y || 0, z = p.z || 0, th = p.th ?? 7;
    const up = floor == null ? (v) => v : (v) => 2 * floor - v;
    const at = (x, yy, zz) => this.project(cam, x, up(yy), zz);
    const face = (x) => [at(x, y - h, z + w), at(x, y + h, z + w), at(x, y + h, z - w), at(x, y - h, z - w)];
    const path = (q) => { g.beginPath(); q.forEach((v, i) => i ? g.lineTo(v[0], v[1]) : g.moveTo(v[0], v[1])); g.closePath(); };
    const F = face(p.x), s = F[0][2];
    if (p.gate) {  // the validator: a gold ring that every word goes through, with the seal of its check
      const R = p.h * 0.46 * (1 + lit * 0.05), circle = (r) => [...Array(49).keys()].map((i) => at(p.x, y + Math.cos(i * Math.PI / 24) * r, z + Math.sin(i * Math.PI / 24) * r));
      g.lineJoin = "round";
      path(circle(R)); g.fillStyle = css(c, (0.05 + 0.4 * lit) * a); g.fill();
      g.strokeStyle = css(c, (0.2 + 0.35 * lit) * a); g.lineWidth = (30 + lit * 22) * s; g.stroke();
      g.strokeStyle = css(mix(c, [255, 255, 255], 0.25 + lit * 0.55), a); g.lineWidth = 13 * s; g.stroke();
      path(circle(R * 0.8)); g.strokeStyle = css(c, 0.5 * a); g.lineWidth = 3 * s; g.stroke();
      if (floor != null) return;
      const [X, Y] = at(p.x, y + R, z), q = (27 + lit * 9) * s;
      g.beginPath(); g.arc(X, Y, q, 0, 7); g.fillStyle = css(mix(c, [255, 255, 255], 0.2 + lit * 0.5), a); g.fill();
      g.beginPath(); g.moveTo(X - q * 0.42, Y); g.lineTo(X - q * 0.1, Y + q * 0.34); g.lineTo(X + q * 0.44, Y - q * 0.32); g.lineCap = "round"; g.strokeStyle = `rgba(11,21,36,${a})`; g.lineWidth = q * 0.26; g.stroke();
      return;
    }
    const B = face(p.x + th), white = [255, 255, 255], bottom = F[0], top = F[1];
    const grad = g.createLinearGradient(0, bottom[1], 0, top[1]);
    if (floor == null) { grad.addColorStop(0, css(mix(c, white, lit * 0.3), a * (0.16 + lit * 0.5))); grad.addColorStop(1, css(mix(c, white, 0.1 + lit * 0.45), a * (0.5 + lit * 0.45))); }
    else { grad.addColorStop(0, css(c, a)); grad.addColorStop(0.75, css(c, 0)); }
    path(F); g.fillStyle = grad; g.fill();
    if (floor != null) return;
    const edge = (q, k) => { path(q); g.fillStyle = css(mix(c, white, k + lit * 0.5), a * (0.78 + lit * 0.2)); g.fill(); };
    edge([F[0], F[1], B[1], B[0]], 0.28);  // the edges of the glass catch the light
    edge([F[1], F[2], B[2], B[1]], 0.5);
    path(F); g.strokeStyle = css(mix(c, white, 0.45), a * 0.5); g.lineWidth = Math.max(1.2 * s, 0.6); g.stroke();
    if (p.h * s > 90) this.neurons(p, at, s, a);
  }
  // a layer is a sheet of neurons: some of them fire when a word goes through, from the middle to the edges
  neurons(p, at, s, a) {
    const g = this.g, c = p.c, white = [255, 255, 255], rows = 6, cols = 4, wave = p.wave ?? 1, fire = Math.max(p.lit || 0, (p.wave == null ? 0 : (1 - wave) ** 1.5));
    g.fillStyle = css(mix(c, white, 0.5), a * 0.55);
    const lit = [];
    g.beginPath();
    for (let i = 0; i < cols; i++) for (let j = 0; j < rows; j++) {
      const u = (i + 0.5) / cols - 0.5, v = (j + 0.5) / rows - 0.5, q = at(p.x, (p.y || 0) + v * p.h, (p.z || 0) + u * p.w), n = noise(Math.round(p.x) * 3.7 + i * 11 + j);
      if (fire > 0.08 && n > 0.45 && Math.hypot(u, v) < 0.16 + wave * 1.1) lit.push([q, n]);
      else { g.moveTo(q[0] + 4.6 * s, q[1]); g.arc(q[0], q[1], 4.6 * s, 0, 7); }
    }
    g.fill();
    if (fire <= 0.08) return;
    g.save(); g.globalCompositeOperation = "lighter";
    for (const [q, n] of lit) { const d = (44 + 46 * n) * s; g.globalAlpha = a * fire * 0.95; g.drawImage(glow(c), q[0] - d / 2, q[1] - d / 2, d, d); }
    if (wave < 1) {  // the wave it leaves behind
      const r = 24 + wave * (Math.min(p.h, p.w) / 2 - 30);
      g.globalAlpha = 1; g.beginPath();
      for (let i = 0; i < 33; i++) { const q = at(p.x, (p.y || 0) + Math.cos(i * Math.PI / 16) * r * 1.3, (p.z || 0) + Math.sin(i * Math.PI / 16) * r); i ? g.lineTo(q[0], q[1]) : g.moveTo(q[0], q[1]); }
      g.strokeStyle = css(mix(c, white, 0.7), a * 0.7 * (1 - wave) ** 1.3); g.lineWidth = 3.2 * s; g.stroke();
    }
    g.restore();
  }
  spark(cam, p) {
    const g = this.g, a = p.a ?? 1, q = this.project(cam, p.x, p.y || 0, p.z || 0), size = (p.size || 130) * q[2];
    g.save(); g.globalCompositeOperation = "lighter";
    if (p.tail) {
      const b = this.project(cam, p.x - p.tail, p.y || 0, p.z || 0), grad = g.createLinearGradient(b[0], b[1], q[0], q[1]);
      grad.addColorStop(0, css(p.c, 0)); grad.addColorStop(1, css(mix(p.c, [255, 255, 255], 0.5), 0.9 * a));
      g.strokeStyle = grad; g.lineWidth = Math.max(size * 0.055, 1.5); g.lineCap = "round"; g.beginPath(); g.moveTo(b[0], b[1]); g.lineTo(q[0], q[1]); g.stroke();
    }
    g.globalAlpha = a; g.drawImage(glow(p.c), q[0] - size / 2, q[1] - size / 2, size, size);
    g.restore();
  }
}
const WHITE = rgb(C.ivory), GOLD = rgb(C.gold);
function near(p, sparks, reach = 70) {  // how much a plate lights up as a spark crosses it, and the wave it leaves
  let m = 0, back = 1e9;
  for (const s of sparks) {
    m = Math.max(m, (s.a ?? 1) * clamp(1 - Math.abs(p.x - s.x + 12) / reach));
    if (s.tail && s.x >= p.x) back = Math.min(back, s.x - p.x);
  }
  if (back < 420) p.wave = back / 420;
  return m;
}

// ---- footage: the dashboard as it was filmed, with its own clock and a camera
let loading = [];
function show(o, r) {  // the last picture filmed before the moment r
  const times = o.src.times;
  let a = 0, b = times.length - 1;
  while (a < b) { const m = (a + b + 1) >> 1; times[m] <= r ? a = m : b = m - 1; }
  if (o.shown !== a) { o.shown = a; o.img.src = `${o.src.dir}/${o.src.files[a]}`; loading.push(o.img.decode().catch(() => {})); }
}
class Phone {  // the app, filmed on its device, in a phone (or a Mac window: frame "mac")
  constructor(parent, scene, pins, frame = "") {
    this.src = FOOTAGE[scene]; this.pins = pins.map(([t, mark, off]) => [t, this.src.marks[mark].t + off]);
    this.el = add(parent, "div", "shot"); this.body = add(this.el, "div", `handset ${frame}`); this.img = add(this.body, "img"); this.img.decoding = "sync";
  }
  draw(t, {x, y, ry = 0, s = 1}) { show(this, keys(this.pins, t, E.lin)); this.body.style.transform = `translate(${x}px, ${y}px) translate(-50%, -50%) rotateY(${ry}deg) scale(${s})`; }
}
class Shot {
  // pins: [[film time, mark (or a filmed time), seconds after it], ...]: the footage is stretched between them.
  constructor(parent, scene, pins, {cam, tilt = [[0, [0, 0, 1]]], tag = null}) {
    this.src = FOOTAGE[scene]; this.scene = scene; this.cam = cam; this.tilt = tilt;
    this.pins = pins.map(([t, mark, off = 0]) => [t, typeof mark === "number" ? mark : this.mark(mark).t + off]);
    this.el = add(parent, "div", "shot"); this.pane = add(this.el, "div", "pane"); this.page = add(this.pane, "div", "page");
    this.img = add(this.page, "img"); this.img.decoding = "sync";
    this.cursor = []; this.clicks = [];
  }
  mark(name) { const m = this.src.marks[name]; if (!m) throw new Error(`${this.scene}: no mark ${name}`); return m; }
  real(t) { return keys(this.pins, t, E.lin); }
  when(mark, off = 0) {  // the film time of something that was filmed
    const r = this.mark(mark).t + off, p = this.pins, i = clamp(p.findIndex((k) => k[1] > r), 1, p.length - 1);
    return lerp(p[i - 1][0], p[i][0], (r - p[i - 1][1]) / (p[i][1] - p[i - 1][1]));
  }
  // the camera that shows a box [x, y, w, h] of the page, above `foot` px left to the words
  static fit([x, y, w, h], {pad = 30, foot = 0, max = 1.9, dx = 0, dy = 0} = {}) {
    const z = Math.min(W / (w + 2 * pad), (H - foot) / (h + 2 * pad), max);
    return [x + w / 2 - dx / z, y + h / 2 + foot / 2 / z - dy / z, z];
  }
  click(mark, travel = 0.8) {
    const t = this.when(mark), [x, y, w, h] = this.mark(mark).box;
    this.cursor.push([t - travel, t, x + w / 2, y + h / 2]); this.clicks.push([t, x + w / 2, y + h / 2]);
    if (!this.hand) {
      this.ring = add(this.page, "div", "ring");
      this.hand = add(this.page, "svg", "cur", `<path d="M2 2v30l8-7 5 12 6-2.500-5-12h11z" fill="#fff" stroke="#0B1524" stroke-width="2.500" stroke-linejoin="round"/>`);
      this.hand.setAttribute("viewBox", "0 0 34 42");
    }
    return t;
  }
  draw(t) {
    show(this, this.real(t));
    let [x, y, z] = keys(this.cam, t);
    const [rx, ry, s] = keys(this.tilt, t);
    if (z >= 1) x = clamp(x, W / 2 / z, W - W / 2 / z);  // never beyond the sides of the page
    this.page.style.transform = `translate(${W / 2}px, ${H / 2}px) scale(${z}) translate(${-x}px, ${-y}px)`;
    this.pane.style.transform = `rotateX(${rx}deg) rotateY(${ry}deg) scale(${s})`;
    if (this.hand) {
      let from = [1500, 1180], pos = from;
      for (const [t0, t1, cx, cy] of this.cursor) { if (t >= t0) { const k = seg(t, t0, t1 - t0 - 0.08, E.io); pos = [lerp(from[0], cx, k), lerp(from[1], cy, k)]; } if (t >= t1) from = [cx, cy]; }
      const last = this.clicks.filter((c) => t >= c[0]).pop(), q = last ? t - last[0] : 9, gone = seg(t, this.clicks[this.clicks.length - 1][0] + 1.2, 0.4);
      Object.assign(this.hand.style, {left: `${pos[0]}px`, top: `${pos[1]}px`, opacity: (1 - gone) * (t >= this.cursor[0][0] ? 1 : 0), transform: `scale(${1.15 - 0.25 * Math.max(0, 1 - Math.abs(q - 0.05) / 0.1)})`});
      Object.assign(this.ring.style, {left: `${last ? last[1] : 0}px`, top: `${last ? last[2] : 0}px`, opacity: last ? Math.max(0, 1 - q / 0.6) : 0, transform: `scale(${0.2 + E.soft(clamp(q / 0.6)) * 1.3})`});
    }
  }
}
