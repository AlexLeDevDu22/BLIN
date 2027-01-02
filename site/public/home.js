// The first page: the film that closes into the mark as the page scrolls, and the four acts of the film of how it works.
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches, head = document.querySelector(".site-head");
const box = document.querySelector(".opening"), stage = box.firstElementChild, cut = document.getElementById("shutter"), g = cut.getContext("2d"), mark = new Path2D(cut.dataset.mark), paper = getComputedStyle(document.body).getPropertyValue("--deep");
let was = -1, W, H, asked = false;

/** All is paper but the mark: first its middle part, larger than the screen, then the whole of it. p: from 0 to 1. */
function shut(p) {
  const d = Math.min(devicePixelRatio || 1, 2), near = Math.max(W / 2 / 69, H / 2 / 34.5) * 1.02, far = Math.min(W * (W < 700 ? 0.86 : 0.62), H * 1.05, 1100) / 460;
  const k = 1 - (1 - p) ** 1.7, size = near * (far / near) ** k, x = 161 + (230 - 161) * k;
  g.setTransform(d, 0, 0, d, 0, 0); g.globalCompositeOperation = "source-over"; g.fillStyle = paper; g.fillRect(0, 0, W, H);
  g.globalCompositeOperation = "destination-out"; g.translate(W / 2, H / 2); g.scale(size, size); g.translate(-x, -135); g.fill(mark);
  // the film draws back with it, but always fills what the mark leaves open
  const back = Math.min(1, Math.max(.8, size * Math.max(x, 460 - x) / (W / 2), size * 135 / (H / 2)));
  stage.style.setProperty("--back", back); stage.style.setProperty("--down", Math.max(0, Math.min(p * .09 * H, H / 2 * back - size * 135)) + "px");
}
function look() {
  asked = false;
  const p = calm ? 0 : Math.min(1, Math.max(0, scrollY / (box.offsetHeight - H)));
  if (p !== was) { was = p; stage.style.setProperty("--p", p); cut.hidden = !p; stage.inert = p > .2; if (p) shut(p); else { stage.style.removeProperty("--back"); stage.style.removeProperty("--down"); } }
  const over = calm ? scrollY < H - 68 : p < .07; head.classList.toggle("night", over); head.classList.toggle("down", !over);
}
function size() { W = stage.clientWidth; H = stage.clientHeight; const d = Math.min(devicePixelRatio || 1, 2); cut.width = W * d; cut.height = H * d; was = -1; look(); }
addEventListener("scroll", () => { if (!asked) { asked = true; requestAnimationFrame(look); } }, {passive: true});
new ResizeObserver(size).observe(stage); size();

// ---- how it works: a button goes to its act, and its line says where the film is
const how = document.querySelector(".acts"), film = how.querySelector("video"), acts = [...how.querySelectorAll("[data-from]")].map((b) => ({b, from: +b.dataset.from, to: +b.dataset.to}));
function tell() {
  const t = film.currentTime;
  for (const {b, from, to} of acts) { const on = t >= from && t < to; if (on) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current"); b.style.setProperty("--at", on ? (t - from) / (to - from) : 0); }
  if (!film.paused) requestAnimationFrame(tell);
}
film.addEventListener("playing", tell); film.addEventListener("seeked", () => { film.classList.add("on"); tell(); });
for (const {b, from} of acts) b.onclick = () => { film.preload = "auto"; film.currentTime = from + .01; if (film.paused && !calm && how.querySelector(".halt").ariaPressed !== "true") film.play().catch(() => {}); };
