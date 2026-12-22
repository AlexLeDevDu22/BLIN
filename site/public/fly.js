// The words of the page live in the world: they come from far away and go past the visitor, as the camera moves on.
import {clamp} from "./world.js";

/** pins: the texts of the scenes. Each one, or each of its .turn, is a group whose pieces move one after the other. */
export function flight(pins) {
  const groups = pins.flatMap((pin, scene) => {
    const turns = [...pin.querySelectorAll(":scope > .turn")];
    return (turns.length ? turns : [pin]).map((el, turn) => {
      for (const h of el.querySelectorAll("h1, h2")) if (!h.querySelector("output")) for (const node of [...h.querySelectorAll("span"), h]) for (const text of [...node.childNodes]) {
        if (text.nodeType !== 3 || !text.data.trim()) continue;
        text.replaceWith(...text.data.split(/(\s+)/).filter(Boolean).map((w) => w.trim() ? Object.assign(document.createElement("span"), {className: "w", textContent: w}) : w));
      }
      const items = [...el.children].flatMap((c) => /^H[12]$/.test(c.tagName) && c.querySelector(".w") ? [...c.querySelectorAll(".w")] : [c]);
      return {pin, el, scene, turn, items, d: NaN, at: []};
    });
  });
  function measure() {  // where each piece rests, without its movement
    for (const g of groups) { g.items.forEach((i) => { i.style.transform = ""; }); g.d = NaN; }
    for (const g of groups) g.at = g.items.map((i) => { const r = i.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; });
  }
  /** where(group): -1 far ahead, 0 here, 1 gone. eye: the point of the screen that the camera flies to. */
  function move(where, eye) {
    const seen = new Map();
    for (const g of groups) {
      const d = clamp(where(g), -1, 1), here = Math.abs(d) < 1; seen.set(g.pin, Math.max(seen.get(g.pin) ?? 0, 1 - Math.abs(d)));
      if (d === g.d) continue;
      g.d = d; const n = g.items.length;
      g.el.classList.toggle("on", Math.abs(d) < 0.5);
      g.items.forEach((item, i) => {
        const o = i / Math.max(1, n - 1), s = item.style;
        if (!here) { s.opacity = 0; s.visibility = "hidden"; return; }
        s.visibility = "";
        if (d === 0) { s.transform = ""; s.opacity = ""; return; }
        let z, a;
        if (d < 0) { const k = 1 - clamp((1 + d) * 1.6 - o * 0.6); z = -2600 * k * k; a = (1 - k) ** 1.5; }
        else { const k = clamp(d * 1.6 - (1 - o) * 0.6); z = 860 * k * k; a = 1 - k ** 1.4; }
        const size = 1000 / (1000 - z), [x, y] = g.at[i];
        s.transform = `translate(${(x - eye[0]) * (size - 1)}px, ${(y - eye[1]) * (size - 1)}px) scale(${size})`; s.opacity = a;
      });
    }
    for (const [pin, k] of seen) { pin.style.setProperty("--shade", k); pin.style.visibility = k ? "" : "hidden"; }
  }
  return {measure, move, groups};
}
