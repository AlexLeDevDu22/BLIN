// What a word meets in each machine of the line: a small drawing per stop, moved by the time. The figures come from giants.js.
import {MODELS, fits, read, size} from "./giants.js";
import {KIND, clamp, rnd, smooth} from "./world.js";

const css = ([r, g, b], a = 1) => `rgba(${r * 255 | 0},${g * 255 | 0},${b * 255 | 0},${a})`;
const GOLD = "#EDBE4F", DIM = "#2A3F5C", TEXT = "#E8EEF5", RED = "#FF7A6B", m = MODELS.kimi, tiny = {};

/** kinds, layers: the machines of the line and what they hold. */
export function drawings(kinds, layers) {
  const cells = (g, w, h, nx, ny, color) => {  // one pixel each on a tiny picture, made larger, then the lines between them: thousands of squares for the price of a few
    const s = Math.min(w / nx, h / ny), o = tiny[`${nx} ${ny}`] ??= Object.assign(document.createElement("canvas"), {width: nx, height: ny}), p = o.getContext("2d"), pic = p.createImageData(nx, ny), px = new Uint32Array(pic.data.buffer);
    for (let i = 0; i < nx * ny; i++) { const c = color(i); if (c) { const v = parseInt(c.slice(1), 16); px[i] = 0xFF000000 | (v & 255) << 16 | v & 0xFF00 | v >> 16; } }
    p.putImageData(pic, 0, 0); g.imageSmoothingEnabled = false; g.drawImage(o, 0, 0, nx * s, ny * s);
    g.globalCompositeOperation = "destination-out"; for (let x = 0; x < nx; x++) g.fillRect((x + 0.76) * s, 0, 0.24 * s, ny * s); for (let y = 0; y < ny; y++) g.fillRect(0, (y + 0.76) * s, nx * s, 0.24 * s); g.globalCompositeOperation = "source-over";
  };
  const font = (g, px) => { g.font = `700 ${px}px "DIN Alternate", "Bahnschrift", "Roboto Condensed", sans-serif`; g.textBaseline = "middle"; };
  return [
    (g, w, h, t) => {  // the word as numbers: one square each, that every layer changes
      const step = Math.floor(t * 5), k = smooth(t * 5 % 1);
      const nx = Math.ceil(Math.sqrt(m.width * w / h));
      cells(g, w, h, nx, Math.ceil(m.width / nx), (i) => { if (i >= m.width) return null; const v = rnd(i + step * 0.37) * (1 - k) + rnd(i + (step + 1) * 0.37) * k; return v > 0.8 ? GOLD : v > 0.5 ? "#5C7DA8" : "#22344E"; });
    },
    (g, w, h, t) => {  // the experts that this layer wakes
      const [some, all] = m.chosen, step = Math.floor(t * 1.4), age = t * 1.4 % 1, on = new Set(); for (let i = 0; on.size < some; i++) on.add(Math.floor(rnd(step * 31 + i) * all));
      cells(g, w, h, 56, all / 56, (i) => on.has(i) ? GOLD : DIM);
      const s = Math.min(w / 56, h / (all / 56)); g.strokeStyle = `rgba(237,190,79,${1 - age})`; g.lineWidth = 1.5;
      for (const i of on) { g.beginPath(); g.arc((i % 56 + 0.4) * s, (Math.floor(i / 56) + 0.4) * s, s * (0.6 + age * 1.6), 0, 7); g.stroke(); }
    },
    (g, w, h, t) => {  // the memory: a square is one GB, those that this word needs light up as they are read
      const n = size(m), need = read(m, 1) / n, round = Math.floor(t / 2.6), head = (t / 2.6 % 1) * 1.25;
      cells(g, w, h, 80, Math.ceil(n / 80), (i) => i >= n ? null : rnd(i + round * 17) < need && i / n < head ? (head - i / n < 0.06 ? TEXT : GOLD) : DIM);
    },
    (g, w, h, t) => {  // the layers, by machine: this one holds a single layer
      let i = 0; const s = w / m.layers;
      kinds.forEach((kind, k) => { for (let n = 0; n < layers[k]; n++, i++) { const me = k === 3, up = me ? 1 : 0.5 + 0.06 * Math.sin(t * 3 - i * 0.35); g.fillStyle = css(KIND[kind], me ? 1 : 0.42); g.fillRect(i * s, h * (1 - up) / 2, s * (me ? 1.5 : 0.62), h * up); } });
    },
    (g, w, h, t) => {  // the jump
      const k = t * 0.8 % 1, x0 = 26, x1 = w - 26, y = h * 0.62, at = smooth(clamp(k * 1.5)), top = h * 0.5;
      g.strokeStyle = DIM; g.lineWidth = 3; g.beginPath(); g.moveTo(x0, y); g.quadraticCurveTo(w / 2, y - top * 1.5, x1, y); g.stroke();
      for (const [x, c] of [[x0, KIND.mini], [x1, KIND.studio]]) { g.fillStyle = css(c); g.fillRect(x - 18, y - 18, 36, 36); }
      const p = (f) => [(1 - f) ** 2 * x0 + 2 * f * (1 - f) * w / 2 + f * f * x1, (1 - f) ** 2 * y + 2 * f * (1 - f) * (y - top * 1.5) + f * f * y];
      for (let j = 0; j < 14; j++) { const f = at - j * 0.014; if (f > 0 && at < 1) { const [x, yy] = p(f); g.fillStyle = `rgba(237,190,79,${(1 - j / 14) ** 2})`; g.beginPath(); g.arc(x, yy, 9 - j * 0.45, 0, 7); g.fill(); } }
      font(g, 21); g.fillStyle = TEXT; g.textAlign = "center"; g.fillText(`${Math.round(18 * at)} ms`, w / 2, y + 8);
    },
    (g, w, h, t) => {  // guesses, checked together
      const rounds = [["could", "have", "written", "this", "that"], ["written", "this", "answer", "all", "by"], ["this", "alone", "today", "with", "it"]], good = [3, 1, 1], r = Math.floor(t / 2.4) % 3, k = t / 2.4 % 1;
      const s = (w - 4 * 8) / 5; g.textAlign = "center";
      rounds[r].forEach((word, i) => {
        const shown = clamp(k * 9 - i * 0.7), done = k > 0.52, ok = i <= good[r], x = i * (s + 8), y = h / 2 - 27;
        g.globalAlpha = shown * (done && !ok ? 0.55 : 1); g.fillStyle = i === 0 || done && ok ? GOLD : "#1C3353"; g.beginPath(); g.roundRect(x, y, s, 54, 10); g.fill();
        font(g, Math.min(21, s / 3.6)); g.fillStyle = i === 0 || done && ok ? "#0B1524" : TEXT; g.fillText(word, x + s / 2, y + 28);
        if (done && !ok) { g.strokeStyle = RED; g.lineWidth = 3; g.beginPath(); g.moveTo(x + 10, y + 28); g.lineTo(x + 10 + (s - 20) * clamp((k - 0.52) * 9), y + 28); g.stroke(); }
      }); g.globalAlpha = 1;
    },
    (g, w, h, t) => {  // the same work done twice: the machine, then the validator over it
      const head = clamp(t / 3 % 1 * 1.3) * w, wave = (x) => h / 2 + (Math.sin(x * 0.05 + 1) * 0.5 + Math.sin(x * 0.021) * 0.6 + Math.sin(x * 0.13) * 0.25) * h * 0.3;
      const draw = (to, color, wide) => { g.strokeStyle = color; g.lineWidth = wide; g.beginPath(); for (let x = 0; x <= to; x += 3) x ? g.lineTo(x, wave(x)) : g.moveTo(x, wave(x)); g.stroke(); };
      draw(w, "#4B6A93", 9); draw(head, GOLD, 3); if (head < w) { g.fillStyle = GOLD; g.beginPath(); g.arc(head, wave(head), 8, 0, 7); g.fill(); }
    },
  ];
}
