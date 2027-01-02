// The drawing of the site: a model seen from the side, one slab for each layer, cut into the machines that hold it. The words of several people
// cross it at once. The line is the one that the router makes in speed.js; only the speed of the words is not real.
import {AIS, KINDS, cut, router} from "./speed.js";

const calm = matchMedia("(prefers-reduced-motion: reduce)").matches, mix = (a, b, k) => `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * k)).join()})`;
const GOLD = [255, 217, 46], PALE = [255, 240, 163];
const whole = (v) => Math.round(v).toLocaleString("en"), GAP = 3.4;  // between two machines, in layers

export function mount(figure) {
  const canvas = figure.querySelector("canvas"), g = canvas.getContext("2d"), who = figure.querySelector(".who"), what = figure.querySelector(".what");
  // the colours are those of the page, by day or by night (base.css)
  const css = getComputedStyle(figure), ink = (name) => css.getPropertyValue("--" + name).trim(), rgb = (name) => [1, 3, 5].map((i) => parseInt(ink(name).slice(i, i + 2), 16)), far = rgb("deep"), day = far[0] > 128;
  const FACES = ["s0", "s1", "s2", "s3"].map(rgb), SIDE = rgb("flank"), TOP = rgb("top"), DIM = day ? [217, 180, 28] : [120, 108, 44], DOT = ink("edge"), FAINT = mix(rgb("edge"), far, 0.6), MONO = `12px ${ink("mono")}`;
  let ai, crew, kind, layers, starts, born = 0, over = -1, seen = false, running = false, W = 0, H = 0, place;
  function choose(key) {
    ai = AIS[key]; const r = router(ai, 10000); kind = KINDS[r.kind]; crew = Array(r.n).fill(kind); layers = cut(ai, crew); starts = layers.map((_, i) => layers.slice(0, i).reduce((s, n) => s + n, 0));
    born = performance.now(); over = -1; say(); size();
  }
  function say() {
    const gb = ai.experts + ai.rest, trillion = ai.params >= 1e12;
    who.textContent = `${ai.name}: ${trillion ? +(ai.params / 1e12).toPrecision(3) + " trillion" : Math.round(ai.params / 1e9) + " billion"} parameters, ${whole(gb)} GB, ${ai.layers} layers.`;
    what.textContent = over < 0 ? `Cut between ${crew.length} ${kind.name}. One of them could hold ${Math.floor(kind.lends / gb * 100)}% of it.`
      : `Machine ${over + 1} of ${crew.length}, ${kind.name}: layers ${starts[over] + 1} to ${starts[over] + layers[over]}, ${whole(layers[over] * gb / ai.layers)} GB.`;
  }
  function size() {
    const d = Math.min(devicePixelRatio || 1, 2); W = canvas.clientWidth; H = canvas.clientHeight; canvas.width = W * d; canvas.height = H * d; g.setTransform(d, 0, 0, d, 0, 0);
    const deep = Math.min(130, W * 0.1), step = (W - deep - 4) / (ai.layers + (crew.length - 1) * GAP), tall = H - deep * 0.5 - 46;
    place = {deep, step, tall, thin: Math.max(1.2, step * 0.6), y: H - 26}; draw(performance.now());
  }
  const at = (layer, machine) => 2 + (layer + machine * GAP) * place.step;
  function slab(x, y, lit, blue, last, dim, seed) {
    const {deep, tall, thin} = place, up = deep * 0.5, fade = (c) => dim ? c.map((v, i) => v + (far[i] - v) * 0.6) : c;
    g.fillStyle = mix(fade(SIDE), DIM, lit); g.beginPath(); g.moveTo(x + thin, y); g.lineTo(x + thin, y - tall); g.lineTo(x + thin + deep, y - tall - up); g.lineTo(x + thin + deep, y - up); g.fill();
    if (last && ai.chosen[0]) {  // the face of the cut: the experts of the layer, and those that this word wakes
      const across = 8, down = Math.round(tall / deep * 8), n = across * down, few = Math.max(2, Math.round(n * ai.chosen[0] / ai.chosen[1]));
      for (let i = 0; i < n; i++) {
        const u = (i % across + 0.5) / across, v = (Math.floor(i / across) + 0.5) / down, on = lit > 0.12 && (i * 7919 + seed * 104729) % n < few;
        g.fillStyle = on ? mix(DIM, GOLD, 0.4 + lit * 0.6) : dim ? FAINT : DOT; g.fillRect(x + thin + u * deep - 1.5, y - v * tall - u * up - 1.5, 3, 3);
      }
    }
    g.fillStyle = mix(fade(TOP), PALE, lit); g.beginPath(); g.moveTo(x, y - tall); g.lineTo(x + thin, y - tall); g.lineTo(x + thin + deep, y - tall - up); g.lineTo(x + deep, y - tall - up); g.fill();
    g.fillStyle = mix(fade(blue), GOLD, lit); g.fillRect(x, y - tall, thin, tall);
  }
  function draw(now) {
    const {deep, step, tall, thin, y} = place, length = ai.layers + (crew.length - 1) * GAP, many = Math.max(3, Math.round(crew.length / 2)), t = calm ? 0.13 : now / 1000 / (6 + length * 0.05);
    const words = [...Array(many).keys()].map((k) => { const p = t + k / many; return {at: (p % 1) * (length + 4) - 2, seed: Math.floor(p) * many + k}; }), old = calm ? 9 : (now - born) / 1000;
    g.clearRect(0, 0, W, H); g.font = MONO; g.textBaseline = "top";
    layers.forEach((n, m) => {
      const dim = over >= 0 && over !== m;
      for (let j = 0; j < n; j++) {
        const layer = starts[m] + j, x = at(layer, m), here = layer + m * GAP; let lit = 0, seed = 0;
        for (const w of words) { const d = w.at - here, v = d < -0.6 ? 0 : d < 0 ? 1 + d / 0.6 : Math.exp(-d / 1.1); if (v > lit) { lit = v; seed = w.seed + layer; } }
        const come = Math.min(1, Math.max(0, old * 2.2 - layer / ai.layers)), k = 1 - (1 - come) ** 3;
        if (k > 0) { g.globalAlpha = k; slab(x, y - lit * Math.min(5, step) + (1 - k) * 40, dim ? lit * 0.5 : lit, FACES[m % 4], j === n - 1, dim, seed); g.globalAlpha = 1; }
      }
      const end = at(starts[m] + n - 1, m) + thin, from = starts[m] + n - 1 + m * GAP;
      if (m < crew.length - 1) for (const w of words) {  // all that goes from a machine to the next one
        const k = (w.at - from) / (GAP + 1); if (k <= 0 || k >= 1) continue;
        g.fillStyle = mix(GOLD, GOLD, 0); const r = Math.min(4, 1.5 + step * 0.25); g.fillRect(end + k * ((GAP + 1) * step - thin) - r, y - tall * 0.42 - (1 - k) * deep * 0.18 - r, r * 2, r * 2);
      }
      const said = n > 1 ? `${starts[m] + 1}-${starts[m] + n}` : `${starts[m] + 1}`;
      if (g.measureText(said).width < n * step + GAP * step - 6) { g.fillStyle = over === m ? ink("ivory") : ink("faint"); g.fillText(said, at(starts[m], m), y + 9); }
    });
  }
  function loop(now) { if (!seen || document.hidden) { running = false; return; } draw(now); requestAnimationFrame(loop); }
  const go = () => { if (seen && !running && !calm) { running = true; requestAnimationFrame(loop); } };
  new IntersectionObserver(([e]) => { seen = e.isIntersecting; go(); }).observe(canvas); document.addEventListener("visibilitychange", go);
  new ResizeObserver(() => { if (canvas.clientWidth !== W || canvas.clientHeight !== H) size(); }).observe(canvas);
  canvas.onpointermove = (e) => { const x = e.offsetX; let m = -1; layers.forEach((n, i) => { if (x >= at(starts[i], i) - 2 && x < at(starts[i] + n, i) + GAP * place.step * 0.7) m = i; }); if (m !== over) { over = m; say(); if (calm) draw(0); } };
  canvas.onpointerleave = () => { over = -1; say(); if (calm) draw(0); };
  const tabs = [...figure.querySelectorAll("[data-ai]")];
  for (const b of tabs) b.onclick = () => { for (const o of tabs) o.ariaPressed = String(o === b); choose(b.dataset.ai); };
  choose(figure.dataset.line);
}
