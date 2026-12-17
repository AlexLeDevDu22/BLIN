"use strict";
// The model drawn as glass: one standing plate of neurons per layer, coloured by the device that holds it,
// and a thicker block for the output head, which picks the next word. Each line of the network is one copy
// of the model. The gold rings are the validator: every hand-off goes through one, at both ends of a line
// and between two devices. Each light is one real token; it crosses the line in the time the devices really
// took, shown three times slower or the eye would miss it. The neurons it wakes up are drawn at random: a
// real layer has a thousand of them.

const HEAD_W = 2.1;      // the output head, in plate widths
const SLOWER = 3, TRIP_MIN = 420, TRIP_MAX = 1100;  // ms a token takes to cross the screen
const FOLLOW_MS = 9000;  // the same trip when following one word
const PALETTE = ["#2FC4AE", "#C9DA62", "#4FC3F7", "#FF9A5A", "#A98BF5", "#6CCB6A", "#F07FB0", "#5C82F5"];
const colors = new Map();  // uid -> its colour, for good: the next free one if its own is taken
function color(uid) {
  if (uid == null) return "#8FA3BD";
  if (!colors.has(uid)) {
    const taken = [...colors.values()], own = [...PALETTE, ...PALETTE].slice(uid % PALETTE.length);
    colors.set(uid, own.slice(0, PALETTE.length).find((c) => !taken.includes(c)) || own[0]);
  }
  return colors.get(uid);
}
const IVORY = [244, 235, 218], GOLD = [237, 190, 79], GREY = [86, 104, 130], RED = [255, 99, 99];
const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const css = (c, a) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a})`;
const mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const ease = (t) => t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2;
const noise = (a, b) => { const v = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return v - Math.floor(v); };  // 0..1, the same each time
const calm = matchMedia("(prefers-reduced-motion: reduce)");

class Stage {
  // Two canvases: the glass, sharp, drawn again only when something moves; the light on top, soft, at
  // every frame. The devices of a simulation share this computer's chip with the page.
  constructor(glass, light, box) {
    this.glass = glass.getContext("2d"); this.light = light.getContext("2d"); this.box = box; this.dirty = true;
    this.lanes = [];      // {devs: [{uid, l0, l1, ready, gone}], y, h, ph, x0, x1, gates, plates}
    this.plates = new Map();  // "lane:layer" -> plate
    this.falling = []; this.sparks = []; this.flash = [];
    this.sprites = new Map();
    this.follow = null;   // {lane, spark}: one word in slow motion
    this.n = 24; this.hero = true; this.w = this.h = 0;
    this.onCaption = this.onLayout = () => {};
    new ResizeObserver(() => requestAnimationFrame(() => this.layout(true))).observe(box);
    requestAnimationFrame((t) => this.frame(t));
  }

  // lanes: [{id, devs: [{uid, l0, l1, ready, gone}]}], in display order. None: the whole model, alone.
  set(lanes, n) {
    this.n = n;
    const was = this.lanes, hero = this.hero;
    this.lanes = lanes.map((l) => ({...was.find((x) => x.id === l.id), ...l}));
    this.hero = !lanes.length;
    if (hero !== this.hero) this.origin = hero ? this.heroGeometry() : null;
    this.layout(false);
    this.origin = null;
  }

  heroGeometry() {
    const u = Math.min(this.w * 0.62 / (this.n + HEAD_W), 46), ph = Math.min(this.h * 0.42, 260);
    const w = u * (this.n + HEAD_W), x0 = (this.w - w) / 2 + u / 2;
    return {u, ph, y: this.h * 0.5, x: (i) => x0 + i * u + (i === this.n ? (HEAD_W - 1) * u / 2 : 0)};
  }

  layout(jump) {
    const W = this.box.clientWidth, H = this.box.clientHeight, dpr = Math.min(devicePixelRatio || 1, 2);
    if (!W || !H) return;
    if (W !== this.w || H !== this.h || dpr !== this.dpr) {
      this.w = W; this.h = H; this.dpr = dpr;
      this.glass.canvas.width = W * dpr; this.glass.canvas.height = H * dpr;
      this.light.canvas.width = W; this.light.canvas.height = H;
    }
    this.dirty = true;
    const want = new Map(), narrow = W <= 760, side = clamp(W * 0.021, 20, 40);
    const q = narrow ? 0 : clamp(W * 0.17, 160, 320), a = narrow ? 0 : clamp(W * 0.215, 190, 430);
    const above = narrow ? 92 : 0, below = narrow ? 120 : 0, top = narrow ? 0 : 26;
    const k = Math.max(this.lanes.length, 1), lh = (H - top) / k;
    this.cols = {q, a, above, below, narrow};
    if (this.hero) {
      const G = this.heroGeometry();
      for (let i = 0; i <= this.n; i++) want.set(`hero:${i}`, {x: G.x(i), y: G.y, u: G.u, ph: G.ph, c: IVORY, fill: 1, i, uid: null, lane: "hero"});
    }
    this.lanes.forEach((L, li) => {
      const y0 = top + li * lh, band = lh - above - below;
      L.top = y0; L.h = lh;
      const compact = !narrow && band < 225, tags = compact ? 50 : 76;  // room for the names under the glass
      L.compact = compact;
      L.ph = clamp(band - tags - 46, 44, 210);
      L.x0 = narrow ? side + 12 : side + q + 62; L.x1 = W - (narrow ? side + 12 : side + a + 66);
      const inner = L.x1 - L.x0, m = L.devs.length, gap = clamp(inner * 0.05, 18, 56);
      const label = Math.min(narrow ? 46 : 104, (inner - gap * (m + 1)) / m * 0.94);  // a device with one layer still needs room for its name
      const units = L.devs.map((d) => d.l1 - d.l0 + (d.l1 === this.n ? HEAD_W : 0));
      let u = (inner - gap * (m + 1)) / units.reduce((s, v) => s + v, 0);
      for (let it = 0; it < 12; it++) {  // shrink the plates until every name fits
        const small = units.filter((v) => v * u < label), rest = units.filter((v) => v * u >= label);
        const next = (inner - gap * (m + 1) - small.length * label) / Math.max(rest.reduce((s, v) => s + v, 0), 1);
        if (Math.abs(next - u) < 0.01 || !small.length) break;
        u = Math.min(u, next);
      }
      u = Math.min(u, 46);
      const used = units.reduce((s, v) => s + Math.max(v * u, label), 0) + gap * (m + 1);
      let x = L.x0 + (inner - used) / 2 + gap;
      L.u = u; L.cy = y0 + above + (band - tags) / 2 + 2;
      L.gates = [L.x0];
      L.devs.forEach((d, j) => {
        const slot = Math.max(units[j] * u, label), c = d.bad ? RED : d.gone ? GREY : rgb(color(d.uid));
        d.x0 = x; d.x1 = x + slot; d.cx = x + slot / 2;
        let px = x + (slot - units[j] * u) / 2 + u / 2;
        for (let i = d.l0; i <= (d.l1 === this.n ? this.n : d.l1 - 1); i++) {
          const w = i === this.n ? HEAD_W : 1;
          want.set(`${L.id}:${i}`, {x: px + (w - 1) * u / 2, y: L.cy, u, ph: L.ph, c, fill: d.ready && !d.gone ? 1 : 0, i, uid: d.uid, lane: L.id, gone: d.gone});
          px += w * u;
        }
        x += slot + gap;
        L.gates.push(j < m - 1 ? x - gap / 2 : L.x1);
      });
      L.rail = L.cy + L.ph / 2 + 16;
    });
    const now = performance.now(), still = jump || calm.matches;
    for (const [key, p] of this.plates) {
      if (want.has(key)) continue;
      this.plates.delete(key);
      if (!still && p.lane !== "hero") this.drop(p, now);
    }
    for (const [key, t] of want) {
      let p = this.plates.get(key);
      if (!p) {
        const o = this.origin;  // a line forms: the plates come out of the whole model, or from above
        p = {x: o ? o.x(t.i) : t.x, y: o ? o.y : t.y - this.h * 0.25, u: o ? o.u : t.u, ph: o ? o.ph : t.ph,
             c: o ? IVORY : t.c, fill: o ? 1 : 0, a: o || t.lane === "hero" ? 1 : 0, lit: 0};
        if (t.lane === "hero") Object.assign(p, {y: t.y, a: 0, fill: 1});
        this.plates.set(key, p);
      } else if (p.uid !== t.uid && !still && !p.gone) this.drop(p, now, 0.5);
      const moved = Math.abs(p.x - t.x) + Math.abs(p.y - t.y) + Math.abs(p.ph - t.ph) > 1 || p.uid !== t.uid;
      const wait = t.i * 26 + (t.lane === "hero" ? 0 : this.lanes.findIndex((l) => l.id === t.lane) * 130);
      if (still) Object.assign(p, t, {a: 1, move: null});
      else if (moved) p.move = {t0: now + wait, d: 950, x: p.x, y: p.y, u: p.u, ph: p.ph, c: p.c, to: t};
      p.want = t; p.i = t.i; p.uid = t.uid; p.lane = t.lane; p.gone = t.gone;
      p.fillAt = now + wait * 0.8;
    }
    this.sparks = this.sparks.filter((s) => this.lanes.includes(s.L) || (s.L = this.lanes.find((l) => l.id === s.L.id && l.devs.length === s.n)));
    this.onLayout();
  }

  drop(p, now, a = 1) {  // the glass of a device that left, or that handed its layers over
    this.falling.push({...p, move: null, t0: now + (p.i % 7) * 35, vx: (Math.random() - 0.5) * 60, a: a * (p.a ?? 1)});
  }

  lane(uids) { return this.lanes.find((l) => l.devs.length === uids.length && l.devs.every((d, i) => d.uid === uids[i])); }

  // One token crossed a line. detail: [{uid, ms, compute}]. Returns in how many ms it reaches the end.
  token(uids, detail, {focus = false, gold = false, text = ""} = {}) {
    const L = this.lane(uids);
    if (!L || calm.matches || document.hidden) return 0;
    const real = detail.reduce((s, d) => s + d.ms, 0);
    const spark = {L, n: L.devs.length, detail, focus, gold, text, t0: performance.now(), real, seen: L.x0};
    if (this.follow) {
      if (focus && this.follow.lane === L.id && !this.follow.spark) { spark.d = FOLLOW_MS; spark.slow = true; this.follow.spark = spark; this.sparks.push(spark); }
      return 0;
    }
    spark.d = clamp(real * SLOWER, TRIP_MIN, TRIP_MAX);
    this.sparks.push(spark);
    return spark.d;
  }

  where(s, t) {  // position of a token at t (0..1): the devices compute, then the validator passes it on
    const L = s.L, parts = [];
    s.detail.forEach((d, j) => {
      const net = s.slow ? s.real * 0.16 : (d.ms - d.compute) * 0.5, work = s.slow ? s.real * (0.25 + d.compute / s.real) : d.compute;
      parts.push([L.gates[j], L.gates[j], net, j, "gate"], [L.gates[j], L.gates[j + 1], work, j, "work"]);
    });
    if (s.slow) parts.push([L.x1, L.x1, s.real * 0.3, s.detail.length, "end"]);
    let left = t * parts.reduce((v, p) => v + p[2], 0);
    for (const p of parts) {
      if (left <= p[2]) return {x: p[0] + (p[1] - p[0]) * (p[2] ? left / p[2] : 1), j: p[3], at: p[4]};
      left -= p[2];
    }
    return {x: L.x1, j: s.detail.length, at: "end"};
  }

  glow(c, size) {  // a soft light, drawn once per colour
    const key = `${c}|${size}`;
    let s = this.sprites.get(key);
    if (!s) {
      s = document.createElement("canvas"); s.width = s.height = size;
      const g = s.getContext("2d"), r = size / 2, grad = g.createRadialGradient(r, r, 0, r, r, r);
      grad.addColorStop(0, css(mix(c, [255, 255, 255], 0.6), 1)); grad.addColorStop(0.18, css(c, 0.65)); grad.addColorStop(0.5, css(c, 0.16)); grad.addColorStop(1, css(c, 0));
      g.fillStyle = grad; g.fillRect(0, 0, size, size);
      this.sprites.set(key, s);
    }
    return s;
  }

  plate(p, dim = 1) {
    const g = this.glass, head = p.i === this.n, a = p.a * dim;
    if (a < 0.01) return;
    const pw = Math.min(p.ph * 0.36, 74), sy = pw * 0.36, th = head ? p.u * (HEAD_W - 0.5) : Math.max(p.u * 0.13, 2.2);
    const x = p.x - pw / 2 + (head ? th / 2 : 0), t = p.y - p.ph / 2 + sy / 2, b = t + p.ph, c = p.c;
    const f = p.fill, hot = mix(c, [255, 255, 255], 0.35);
    const side = new Path2D(`M${x} ${t}L${x + pw} ${t - sy}V${b - sy}L${x} ${b}Z`);
    Object.assign(p, {side, left: x, top: t, th, pw, sy});  // where the light falls
    if (f > 0.01) {  // the glass fills from the bottom as the device loads the layer
      const grad = g.createLinearGradient(x, b, x + pw, t - sy);
      grad.addColorStop(0, css(c, a * 0.13));
      grad.addColorStop(1, css(c, a * 0.38));
      g.save();
      if (f < 1) { g.beginPath(); g.rect(x - th - 2, b - sy - p.ph * f, pw + th + 4, p.ph * f + sy + 2); g.clip(); }
      g.fillStyle = grad; g.fill(side);
      g.fillStyle = css(mix(c, hot, 0.3), a * (head ? 0.5 : 0.85));
      g.fillRect(x - th, t, th, p.ph);  // the front edge
      g.beginPath(); g.moveTo(x - th, t); g.lineTo(x, t); g.lineTo(x + pw, t - sy); g.lineTo(x + pw - th, t - sy); g.closePath();
      g.fillStyle = css(hot, a * 0.55); g.fill();
      g.restore();
    }
    if (!head && f > 0.5) {
      g.fillStyle = css(mix(c, [255, 255, 255], 0.45), a * 0.5); g.beginPath();
      for (const [nx, ny, r] of this.neurons(p)) { g.moveTo(nx + r, ny); g.arc(nx, ny, r, 0, 7); }
      g.fill();
    }
    g.lineWidth = 1; g.strokeStyle = css(f > 0.5 ? hot : c, a * (f > 0.5 ? 0.55 : 0.5));
    if (f < 0.5) g.setLineDash([3, 4]);
    g.stroke(side); g.setLineDash([]);
    if (head && f > 0.5 && p.ph > 70) {
      g.fillStyle = css([255, 255, 255], a * 0.9);
      g.font = `700 ${Math.min(th * 0.52, 30)}px "DIN Alternate", "Bahnschrift", sans-serif`; g.textAlign = "center"; g.textBaseline = "middle";
      g.fillText("Aa", x - th / 2, t + p.ph / 2);
    }
  }

  neurons(p) {  // the layer's neurons, on its plate: [x, y, radius, distance to the middle]
    const cols = p.u < 12 ? 2 : 3, rows = clamp(Math.round(p.ph / 19), 3, 9), out = [], size = clamp(p.ph / 85, 1, 2.2);
    for (let i = 0; i < cols; i++) for (let j = 0; j < rows; j++) {
      const a = (i + 0.5) / cols, b = (j + 0.5) / rows;
      out.push([p.left + a * p.pw, p.top - a * p.sy + b * p.ph, size, Math.hypot((a - 0.5) * 0.5, b - 0.5) * 2]);
    }
    return out;
  }

  fire(g, p, next, now) {  // a token crosses the layer: a wave runs through its neurons, and some talk to the next layer
    const k = p.lit * this.dim(p.lane), age = (now - p.hit) / 1000, wave = age * 3.4, c = mix(p.c, [255, 255, 255], 0.34);
    g.fillStyle = css(c, 0.34 * k); g.fill(p.side);
    g.fillStyle = css(mix(p.c, [255, 255, 255], 0.75), 0.85 * k); g.fillRect(p.left - p.th, p.top, p.th, p.ph);
    if (p.i === this.n) { g.fillStyle = css(c, 0.4 * k); g.fill(p.side); return; }
    const own = this.neurons(p), awake = [];
    if (p.power > 0.5 && wave < 1.3) {  // the wave's front
      g.save(); g.clip(p.side); g.strokeStyle = css([255, 255, 255], 0.5 * k * (1.3 - wave)); g.lineWidth = 1.6; g.beginPath();
      for (let i = 0; i <= 20; i++) { const t = i / 20 * Math.PI * 2, a = 0.5 + Math.cos(t) * wave, b = 0.5 + Math.sin(t) * wave * 0.5; g[i ? "lineTo" : "moveTo"](p.left + a * p.pw, p.top - a * p.sy + b * p.ph); }
      g.stroke(); g.restore();
    }
    const glow = this.glow(p.c, 64);
    own.forEach(([x, y, r, d], i) => {
      const on = Math.min(noise(p.seed, i) * 1.3, 1) * clamp((wave - d) * 5, 0, 1) * k;
      if (on < 0.12) return;
      if (on > 0.45) awake.push([x, y, on]);
      const s = r * (5 + on * 8);
      g.globalAlpha = Math.min(on * 1.2, 1); g.drawImage(glow, x - s, y - s, s * 2, s * 2); g.globalAlpha = 1;
      g.fillStyle = css([255, 255, 255], on); g.beginPath(); g.arc(x, y, r * (1 + on * 0.5), 0, 7); g.fill();
    });
    if (!next || p.power < 0.5 || p.u < 9) return;
    const there = next.side ? this.neurons(next) : null;
    g.strokeStyle = css(c, 0.5 * k); g.lineWidth = 0.9; g.beginPath();
    awake.slice(0, 7).forEach(([x, y], i) => {  // into neurons of the next layer, or together into the validator's ring
      const [tx, ty] = there ? there[Math.floor(noise(p.seed + 9, i) * there.length)] : [next.x, next.y];
      g.moveTo(x, y); g.lineTo(tx, ty);
    });
    g.stroke();
  }

  gate(g, x, L, on, dim) {  // the validator: a ring every hand-off goes through
    const ry = clamp(L.ph * 0.31, 15, 58) * (1 + on * 0.1), rx = ry * 0.4, foot = L.rail + 6, size = clamp(ry * 0.2, 5, 10);
    const ring = (k) => { g.beginPath(); g.ellipse(x, L.cy, rx * k, ry * k, 0, 0, 7); };
    if (on > 0.02) { ring(1); g.fillStyle = css(GOLD, 0.42 * on * dim); g.fill(); }
    g.strokeStyle = css(GOLD, (0.16 + on * 0.5) * dim); g.lineWidth = 5 + on * 5; ring(1); g.stroke();
    g.strokeStyle = css(mix(GOLD, [255, 255, 255], 0.25 + on * 0.5), dim); g.lineWidth = 2; ring(1); g.stroke();
    g.strokeStyle = css(GOLD, 0.45 * dim); g.lineWidth = 1; ring(0.74); g.stroke();
    g.beginPath(); g.moveTo(x, L.cy + ry); g.lineTo(x, foot); g.stroke();
    const y = L.cy - ry, s = size * (1 + on * 0.25);  // its seal: what went through is recorded, and may be checked
    g.fillStyle = css(mix(GOLD, [255, 255, 255], on * 0.5), dim); g.beginPath(); g.arc(x, y, s, 0, 7); g.fill();
    g.strokeStyle = css([11, 21, 36], dim); g.lineWidth = s * 0.24; g.lineCap = g.lineJoin = "round";
    g.beginPath(); g.moveTo(x - s * 0.42, y + s * 0.02); g.lineTo(x - s * 0.1, y + s * 0.34); g.lineTo(x + s * 0.44, y - s * 0.32); g.stroke();
    g.lineCap = "butt";
    g.fillStyle = css(GOLD, dim); g.beginPath(); g.arc(x, foot, 2.6, 0, 7); g.fill();
  }

  frame(now) {
    requestAnimationFrame((t) => this.frame(t));
    if (!this.w || document.hidden || now - (this.last || 0) < 30) return;  // 30 images a second: the devices may share this computer
    const dt = Math.min(now - (this.last || now), 60), list = [...this.plates.values()], g = this.light;
    this.last = now;
    // ---- where everything is
    for (const p of list) {
      const m = p.move;
      if (m && now >= m.t0) {
        const t = Math.min((now - m.t0) / m.d, 1), e = ease(t), to = m.to;
        p.x = m.x + (to.x - m.x) * e; p.y = m.y + (to.y - m.y) * e - Math.sin(Math.PI * t) * Math.min(Math.abs(to.x - m.x) * 0.12, 60);
        p.u = m.u + (to.u - m.u) * e; p.ph = m.ph + (to.ph - m.ph) * e; p.c = mix(m.c, to.c, e); p.a = Math.min(p.a + dt / 260, 1);
        if (t >= 1) p.move = null;
        this.dirty = true;
      } else if (!m && (p.a < 1 || p.c !== p.want.c)) { p.c = p.want.c; p.a = Math.min(p.a + dt / 400, 1); this.dirty = true; }
      const f = p.want.fill;
      if (f !== p.fill && now >= p.fillAt && !(m && f > p.fill)) { p.fill = f > p.fill ? Math.min(p.fill + dt / 420, f) : Math.max(p.fill - dt / 260, f); this.dirty = true; }
      p.lit = Math.max(0, p.lit - dt / 420 * (0.35 + p.lit));
    }
    for (const s of this.sparks) {
      s.t = (now - s.t0) / s.d;
      const at = this.where(s, clamp(s.t, 0, 1));
      for (const p of list) if (p.lane === s.L.id && p.x > s.seen - 2 && p.x <= at.x + 3) {
        const power = s.slow ? 1 : s.focus ? 0.95 : 0.34;
        if (power >= p.lit - 0.01 && (!p.lit || !s.slow || p.lit < 0.9)) { p.hit = now; p.seed = Math.random() * 99; p.power = power; }
        p.lit = Math.max(p.lit, power);
      }
      s.x = at.x; s.seen = s.slow ? at.x - s.L.u * 1.1 : at.x;  // in slow motion the plate around the light stays lit
      s.L.hit = s.L.hit || new Map();
      for (const x of s.L.gates) if (Math.abs(x - at.x) < 14) s.L.hit.set(x, now);
      if (s.slow) this.onCaption(s, at);
    }
    const ended = this.sparks.filter((s) => s.t >= 1);
    if (ended.length) {
      this.sparks = this.sparks.filter((s) => s.t < 1);
      if (this.follow && ended.includes(this.follow.spark)) { this.follow.spark = null; this.onCaption(null); }
    }
    if (this.dirty || this.falling.length) this.drawGlass(list, now);
    // ---- the light: lit plates, the validator's gates, the tokens
    g.clearRect(0, 0, this.w, this.h);
    const lit = list.filter((p) => p.lit >= 0.02 && p.fill >= 0.5 && p.side);
    for (const p of lit) {
      const L = this.lanes.find((l) => l.id === p.lane), next = this.plates.get(`${p.lane}:${p.i + 1}`);
      const ring = L && {x: L.gates.find((x) => x > p.x), y: L.cy};
      this.fire(g, p, next && next.uid === p.uid ? next : ring?.x ? ring : null, now);
    }
    g.globalCompositeOperation = "lighter";
    for (const s of this.sparks) {
      const c = s.gold ? GOLD : IVORY, size = s.slow ? 150 : s.focus ? 78 : 40, y = s.L.cy, tail = s.slow ? 90 : s.focus ? 120 : 70;
      const a = Math.min(1, (1 - s.t) * 9, s.t * 12 + 0.2) * (s.focus ? 0.95 : 0.6), from = Math.max(s.x - tail, s.L.x0), th = s.focus ? 3 : 1.6;
      const grad = g.createLinearGradient(s.x - tail, 0, s.x, 0);
      grad.addColorStop(0, css(c, 0)); grad.addColorStop(1, css(c, 0.75 * a));
      g.fillStyle = grad; g.fillRect(from, y - th / 2, s.x - from, th);
      g.globalAlpha = a; g.drawImage(this.glow(c, 128), s.x - size / 2, y - size / 2, size, size); g.globalAlpha = 1;
    }
    g.globalCompositeOperation = "source-over";
    for (const L of this.lanes) for (const [x, t] of L.hit || []) if (now - t < 420) this.gate(g, x, L, (1 - (now - t) / 420) ** 1.6, this.dim(L.id));
  }

  dim(id) { return this.follow && this.follow.lane !== id ? 0.22 : 1; }

  drawGlass(list, now) {
    const g = this.glass;
    this.dirty = false;
    g.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    g.clearRect(0, 0, this.w, this.h);
    for (const L of this.lanes) {  // the validator's rail
      g.strokeStyle = css(GOLD, 0.5 * this.dim(L.id)); g.lineWidth = 1.5;
      g.beginPath(); g.moveTo(L.x0, L.rail + 6); g.lineTo(L.x1, L.rail + 6); g.stroke();
    }
    if (this.lanes.length && !this.cols.narrow) {
      const a = this.lanes[0], z = this.lanes[this.lanes.length - 1];
      g.strokeStyle = css(GOLD, 0.5); g.lineWidth = 1.5; g.beginPath(); g.moveTo(a.x0, a.top + 4); g.lineTo(a.x0, z.rail + 6); g.stroke();
    }
    for (const p of list) if (p.lane === "hero") this.plate(p);
    for (const L of this.lanes) {
      const items = list.filter((p) => p.lane === L.id).sort((a, b) => a.x - b.x);
      for (const p of items) this.plate(p, this.dim(L.id));
      for (const x of L.gates) this.gate(g, x, L, 0, this.dim(L.id));
    }
    for (const f of this.falling) {
      const t = (now - f.t0) / 1000;
      this.plate(t < 0 ? f : {...f, x: f.x + f.vx * t, y: f.y + 620 * t * t, c: mix(f.c, GREY, Math.min(t * 1.5, 1)), a: f.a * (1 - t / 0.8)});
    }
    const left = this.falling.length;
    this.falling = this.falling.filter((f) => now - f.t0 < 800);
    if (left && !this.falling.length) this.dirty = true;  // wipe the last of them
  }
}
