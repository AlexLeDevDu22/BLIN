// The model drawn as its layers, one bar each, and its tokens: as many cross in a second as speed.js says. Twice at the same width: the traditional way,
// where one machine holds everything and most of it is in slow memory, and with BLIN, where a line of machines shares it.
const CROSS = 1.6, SLOW = 7;  // seconds that a token takes to cross the whole model in fast memory; how much slower the drawing goes in the ordinary one
const chance = (n) => { const x = Math.sin(n * 12.9898) * 43758.5453; return x - Math.floor(x); };

/** Tokens that a dot stands for, so that a drawing of this width does not fill up. */
export const dot = (rate, width) => Math.max(1, Math.ceil(rate * CROSS / (width * 0.8)));

/** canvas: where. calm: nothing moves. */
export function layers(canvas, calm) {
  const g = canvas.getContext("2d"); let bars = [], flow = null;
  return {
    /** parts: [{many, fast}], the layers that go together. gap: pixels between two parts. rate: tokens per second. each: how many a dot is. */
    set(parts, gap, rate, each) {
      const w = canvas.clientWidth, h = canvas.clientHeight, dpr = Math.min(devicePixelRatio || 1, 2); canvas.width = w * dpr; canvas.height = h * dpr; g.setTransform(dpr, 0, 0, dpr, 0, 0);
      const all = parts.reduce((s, p) => s + p.many, 0), one = (w - gap * (parts.length - 1)) / all; let x = 0; bars = [];
      for (const {many, fast} of parts) { for (let l = 0; l < many; l++) bars.push({x: x + l * one, w: Math.max(1, Math.min(one, many - l) * one > one ? one - Math.min(3, one * 0.3) : (many - l) * one - 1), fast}); x += many * one + gap; }
      const slow = bars.find((b) => !b.fast), quick = !w ? 0 : slow ? slow.x / w : 1, s1 = quick * CROSS, s2 = (1 - quick) * CROSS * SLOW, s = s1 + s2, n = Math.ceil(rate * s / each);
      flow = rate > 0 && w ? {n, s, turn: s1 / s, quick, cycle: n * each / rate, w, h} : null; if (!flow) this.draw(0);
    },
    draw(t) {
      const w = canvas.clientWidth, h = canvas.clientHeight; g.clearRect(0, 0, w, h);
      for (const b of bars) { g.fillStyle = b.fast ? "#28426B" : "#171D29"; g.fillRect(b.x, 0, b.w, h); if (!b.fast) { g.strokeStyle = "#5C3A3D"; g.lineWidth = 1; g.strokeRect(b.x + 0.5, 0.5, Math.max(0, b.w - 1), h - 1); } }
      if (!flow) return;
      for (let i = 0; i < flow.n; i++) {
        const k = ((calm ? 3 : t / 1000) / flow.cycle + (i + 0.6 * chance(i)) / flow.n) % 1 * flow.cycle / flow.s; if (k >= 1) continue;  // it has not come in yet
        const fast = k < flow.turn, x = fast ? k / flow.turn * flow.quick : flow.quick + (k - flow.turn) / (1 - flow.turn) * (1 - flow.quick);
        g.fillStyle = fast ? "#F1E24A" : "#C98A86"; g.fillRect(x * w - 2, 6 + Math.floor(chance(i + 0.5) * (h - 14) / 7) * 7, 4, 3);
      }
    },
  };
}
