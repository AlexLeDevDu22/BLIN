// Try to break it: the visitor slashes the machines of a line while it writes an answer. A slash unplugs, a tap makes it lie.
import {MACHINES} from "./giants.js";
import {clamp, rnd, smooth} from "./world.js";

const $ = (id) => document.getElementById(id);
export const TEXT = ("Once there was a mind too large for any machine on Earth. So thousands of machines shared it. Each one kept a few of its layers, "
  + "and every word ran through them all, from one city to the next. Some machines left in the middle of a sentence. Others lied. "
  + "Each time, somebody else took their place, and the story went on from the very same word.").split(" ");
const LIES = "banana seven purple moon never cheese minus sideways nobody yesterday".split(" ");
const BURST = 1.1, EMPTY = 1.9, BACK = 3.4, LIAR = 3.2;  // seconds

/** kinds: the machines. boxes(): where they are on the screen, [left, top, right, bottom]. */
export function game({world, kinds, boxes, open, calm}) {
  const N = kinds.length, down = Array(N).fill(null), count = {words: 0, lost: 0, liars: 0}, blade = $("blade"), g = blade.getContext("2d"), reply = $("reply");
  let trail = [], press = null, clock = 0, played = calm, hint = 0, flow = 0, rush = 0, word = 0, next = 0, shake = 0;
  const say = (html) => { $("broken").innerHTML = html; }, name = (i) => MACHINES[kinds[i]].name;
  const show = () => { for (const k in count) $(k).textContent = count[k].toLocaleString("en"); };

  function cut(i, liar = false) {
    if (down[i] && !(liar && down[i].lies)) return;
    down[i] = {t: 0, late: down.filter((d) => d && !d.lies).length * 0.28}; count[liar ? "liars" : "lost"]++; show(); shake = 1;
    const gone = down.filter((d) => d && !d.lies).length;
    if (liar) say("<b>Caught.</b> Banned, and paid nothing. On our testnet: 25 seconds.");
    else say(gone === N ? "<b>All of them!</b> The answer waits for a whole new line." : gone > 1 ? `<b>${gone} machines gone.</b> The answer waits.` : `<b>${name(i)}, gone.</b> The answer waits.`);
  }
  function lie(i) { if (down[i]) return; down[i] = {t: 0, lies: true}; say("<b>It lies.</b> Its words come out wrong…"); }
  const any = () => { const free = [...Array(N).keys()].filter((i) => !down[i]); return free[Math.floor(Math.random() * free.length)]; };
  $("unplug").onclick = () => { played = true; const i = any(); if (i !== undefined) cut(i); };
  $("lie").onclick = () => { played = true; const i = any(); if (i !== undefined) lie(i); };

  function across(a, b) {  // the machines that a stroke goes through
    const steps = Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 8)), out = new Set();
    boxes().forEach((r, i) => { if (r) for (let s = 0; s <= steps; s++) { const x = a[0] + (b[0] - a[0]) * s / steps, y = a[1] + (b[1] - a[1]) * s / steps; if (x > r[0] && x < r[2] && y > r[1] && y < r[3]) out.add(i); } });
    return out;
  }
  const free = (e) => open() && !e.target.closest?.("a, button, input, dialog");
  addEventListener("pointerdown", (e) => { if (e.button === 0 && free(e)) { press = {at: [e.clientX, e.clientY], moved: 0}; trail = [[e.clientX, e.clientY, clock]]; } });
  addEventListener("pointermove", (e) => {
    if (!press) return;
    const now = [e.clientX, e.clientY]; press.moved += Math.hypot(now[0] - press.at[0], now[1] - press.at[1]);
    if (press.moved > 14) { played = true; for (const i of across(press.at, now)) cut(i); trail.push([...now, clock]); }
    press.at = now;
  });
  addEventListener("pointerup", () => { if (press && press.moved <= 14) for (const i of across(press.at, press.at)) { played = true; lie(i); break; } press = null; });
  addEventListener("pointercancel", () => { press = null; });

  function write() {  // the answer, one word after the other
    const wrong = down.some((d) => d?.lies && d.t > 0.5), s = document.createElement("span");
    s.textContent = `${wrong ? LIES[Math.floor(Math.random() * LIES.length)] : TEXT[word % TEXT.length]} `; if (wrong) s.className = "wrong"; else word++;
    reply.append(s); while (reply.childElementCount > 26) reply.firstChild.remove();
    count.words++; show();
  }
  for (let i = 0; i < 16; i++) write(); count.words = 0; show();

  function draw() {
    const w = innerWidth, h = innerHeight, d = Math.min(devicePixelRatio || 1, 2);
    trail = trail.filter((p) => clock - p[2] < 0.3);
    if (!trail.length) { if (blade.width > 1) blade.width = blade.height = 1; return; }
    if (blade.width !== Math.round(w * d)) { blade.width = Math.round(w * d); blade.height = Math.round(h * d); }
    g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, w, h); g.lineCap = "round";
    for (const [wide, color] of [[16, "237,190,79"], [5, "255,250,238"]]) for (let i = 1; i < trail.length; i++) {
      const k = (1 - (clock - trail[i][2]) / 0.3) * i / trail.length; g.strokeStyle = `rgba(${color},${wide > 9 ? k * 0.35 : k})`; g.lineWidth = wide * k; g.beginPath(); g.moveTo(trail[i - 1][0], trail[i - 1][1]); g.lineTo(trail[i][0], trail[i][1]); g.stroke();
    }
  }
  return {
    down,
    /** Moves the game by dt seconds; seen: the visitor looks at it. Gives the clock of the words, and how much the camera shakes. */
    step(dt, seen) {
      clock += dt; draw();
      if (seen && !played) {  // nobody dares: the page shows the gesture, once
        hint += dt; const b = hint > 2.6 && boxes()[2], k = (hint - 2.6) / 0.32;
        if (b) { const a = [b[0] - 90, b[1] - 20], z = [b[2] + 90, b[3] + 10], at = [a[0] + (z[0] - a[0]) * k, a[1] + (z[1] - a[1]) * k]; trail.push([...at, clock]); if (k > 0.55 && !down[2]) cut(2); if (k >= 1) played = true; }
      }
      let waits = false;
      down.forEach((d, i) => {
        const o = i * 4, p = world.part;
        if (!d) { p[o + 1] = p[o + 3] = 0; p[o + 2] = 0; return; }
        d.t += dt;
        if (d.lies) { p[o + 2] = smooth(clamp(d.t / 0.4)); if (d.t > 1.8 && !d.told) { d.told = true; say("The network computes its work again…"); } if (d.t > LIAR) cut(i, true); return; }
        waits = true;
        const t = d.t, back = clamp((t - EMPTY - d.late) / (BACK - EMPTY));
        p[o + 1] = back ? 0 : t < BURST ? 1 - (1 - t / BURST) ** 2 : Math.min(1.5, 1 + (t - BURST) / 0.6 * 0.5);
        p[o + 3] = back ? 1 - smooth(back) : 0; if (back) p[o + 2] = 0;
        if (back === 1) { down[i] = null; if (!down.some((x) => x && !x.lies)) { rush = 1.6; say("<b>Replaced.</b> The answer goes on. On our testnet: 12 seconds."); } }
      });
      rush = Math.max(0, rush - dt); shake = Math.max(0, shake - dt * 2.6);
      const speed = waits ? 0 : rush ? 2.6 : 1; flow += dt * speed * 1.5;
      if (seen && speed && (next -= dt * speed) < 0) { next = 0.24; write(); }
      return {flow, shake: shake ** 2, scan: down.map((d) => d?.lies ? clamp((d.t - 1.8) / 0.5) : 0)};
    },
    wrongFrom: () => down.findIndex((d) => d?.lies && d.t > 0.4),
  };
}
