// The first page: the mark in black glass, drawn live, that turns and comes to lie in the white page that closes around it; then the four acts of the film of how it works.
import {logo} from "./logo.js";
const head = document.querySelector(".site-head"), $ = (id) => document.getElementById(id);
const box = document.querySelector(".opening"), stage = box.firstElementChild, glass = $("logo"), cut = $("shutter"), halt = stage.querySelector(".halt"), g = cut.getContext("2d"), parts = JSON.parse(cut.dataset.parts), mark = new Path2D(parts.join("")), paper = getComputedStyle(document.body).getPropertyValue("--deep");
const draw = logo(glass, parts), calm = !draw || matchMedia("(prefers-reduced-motion: reduce)").matches, clamp = (x) => Math.max(0, Math.min(1, x)), mix = (a, b, k) => a + (b - a) * k, soft = (x) => { x = clamp(x); return x * x * x * (x * (x * 6 - 15) + 10); };
const LEAD = .3, LAID = .46;  // the white page starts to close here, and from here the object lies exactly in it: parts of the scroll
let W, H, p = 0, q = -1, time = 3.1, lit = calm ? 1 : 0, was = 0, on = false, near = false, slow = 0, sharp = Math.min(devicePixelRatio || 1, 2);

/** The opening in the white page: first the middle bar, larger than the window, then the whole mark. k: from 0 to 1. */
function hole(k) {
  const wide = Math.max(W / 2 / 69, H / 2 / 34.5) * 1.02, far = Math.min(W * (W < 700 ? .86 : .62), H * 1.05, 1100) / 460; k = 1 - (1 - k) ** 1.7;
  return {size: wide * (far / wide) ** k, x: mix(161, 230, k)};
}
function shut(k) {
  const d = Math.min(devicePixelRatio || 1, 2), {size, x} = hole(k);
  g.setTransform(d, 0, 0, d, 0, 0); g.globalCompositeOperation = "source-over"; g.fillStyle = paper; g.fillRect(0, 0, W, H);
  g.globalCompositeOperation = "destination-out"; g.translate(W / 2, H / 2); g.scale(size, size); g.translate(-x, -135); g.fill(mark);
}
/** One camera from the top of the page to the end: its own place first, then the one that lays the mark in the opening. */
function camera(q) {
  const tall = W / H < .8, {size, x} = hole(clamp((q - LEAD) / (1 - LEAD))), k = soft(q / LAID), a = tall ? {az: -1.27, el: .55, fov: .8, scale: Math.min(H / 399, W / 190), up: .2} : {az: .235, el: .54, fov: .63, scale: Math.min(H / 345, W / 560), up: .2};
  return {az: mix(a.az + .05 * Math.sin(time * .5), 0, k), el: mix(a.el + .02 * Math.sin(time * .37), Math.PI / 2, k), fov: mix(a.fov, .36, k), scale: a.scale * (size / a.scale) ** k, up: a.up * (1 - k), x: (x - 230) * k, z: 0};
}
function frame(now) {
  const dt = Math.min(.05, (now - was) / 1000); was = now; on = false;
  const q0 = q; q = calm || q < 0 ? p : Math.abs(p - q) < 1e-4 ? p : q + (p - q) * (1 - Math.exp(-dt * 13));
  const runs = near && !calm && halt.ariaPressed !== "true"; if (runs) time += dt; if (lit < 1) lit = Math.min(1, lit + dt / 1.3);
  if (q !== q0) {
    const k = clamp((q - LEAD) / (1 - LEAD)); stage.style.setProperty("--p", q); stage.inert = q > .2; cut.hidden = !k; if (k) shut(k);
    const over = calm ? scrollY < H - 68 : !k || H / 2 - 35 * hole(k).size < 30; head.classList.toggle("night", over); head.classList.toggle("down", !over);
  }
  draw?.(camera(q), time, soft(lit), W, H);
  // a slow machine gets fewer points, never fewer pictures
  if (runs && dt > .024) { if (++slow > 40 && sharp > 1) { sharp = Math.max(1, sharp * .75); slow = 0; size(); } } else if (slow) slow -= .5;
  if (near && !document.hidden && (runs || q !== p || lit < 1)) wake();
}
function wake() { if (!on) { on = true; requestAnimationFrame(frame); } }
function look() { p = calm ? 0 : clamp(scrollY / (box.offsetHeight - H)); if (calm) q = -1; wake(); }
function size() { W = stage.clientWidth; H = stage.clientHeight; const d = Math.min(devicePixelRatio || 1, 2); cut.width = W * d; cut.height = H * d; glass.width = W * sharp; glass.height = H * sharp; q = -1; look(); }
stage.classList.toggle("still", !draw); halt.hidden = calm;
halt.onclick = () => { const stop = halt.ariaPressed !== "true"; halt.ariaPressed = stop; halt.ariaLabel = stop ? "Play the film" : "Stop the film"; wake(); };
new IntersectionObserver(([e]) => { near = e.isIntersecting; if (near) wake(); }).observe(stage);
document.addEventListener("visibilitychange", wake); addEventListener("scroll", look, {passive: true}); new ResizeObserver(size).observe(stage); size();

// ---- how it works: a button goes to its act, and its line says where the film is
const how = document.querySelector(".acts"), film = how.querySelector("video"), acts = [...how.querySelectorAll("[data-from]")].map((b) => ({b, from: +b.dataset.from, to: +b.dataset.to}));
function tell() {
  const t = film.currentTime;
  for (const {b, from, to} of acts) { const on = t >= from && t < to; if (on) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current"); b.style.setProperty("--at", on ? (t - from) / (to - from) : 0); }
  if (!film.paused) requestAnimationFrame(tell);
}
film.addEventListener("playing", tell); film.addEventListener("seeked", () => { film.classList.add("on"); tell(); });
for (const {b, from} of acts) b.onclick = () => { film.preload = "auto"; film.currentTime = from + .01; if (film.paused && !calm && how.querySelector(".halt").ariaPressed !== "true") film.play().catch(() => {}); };
