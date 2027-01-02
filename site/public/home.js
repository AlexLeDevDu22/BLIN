// The first page: as it scrolls, the camera turns around the mark of the film and comes to face it, and all becomes paper around it. Then the four acts of how it works.
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches, head = document.querySelector(".site-head"), clamp = (x) => Math.min(1, Math.max(0, x)), soft = (x) => { x = clamp(x); return x * x * (3 - 2 * x); };
const box = document.querySelector(".opening"), stage = box.firstElementChild, live = stage.querySelector("video"), cut = document.getElementById("shutter"), g = cut.getContext("2d"), bars = new Path2D(cut.dataset.mark), answer = new Path2D(cut.dataset.answer), paper = getComputedStyle(document.body).getPropertyValue("--deep");
const TURNED = .72, WIDE = .7;  // the camera has arrived at this point of the scroll, and the mark then takes this part of the picture (scripts/video/studio/scenes.js)
const [name, w, h] = matchMedia("(max-aspect-ratio: 3/4)").matches ? ["rise", 720, 1280] : ["turn", 1600, 900];  // as the film under it
let W, H, p = 0, q = 0, then = 0, asked = false, all = [], ready = false; const near = new Map();

/** The pictures of the turn, in one file: how many, the length of each, and all of them. */
async function load() {
  const file = await (await fetch(`/films/${name}.reel`)).blob(), n = new DataView(await file.slice(0, 4).arrayBuffer()).getUint32(0, true), long = new DataView(await file.slice(4, 4 + 4 * n).arrayBuffer());
  for (let i = 0, at = 4 + 4 * n; i < n; i++) { const l = long.getUint32(4 * i, true); all.push(file.slice(at, at + l, "image/webp")); at += l; }
  for (let i = 0; i < 8; i++) fetchOne(i);
}
/** Only the pictures around the present one are opened: a hundred of them would fill the memory of a phone. */
function fetchOne(i) { if (!all[i] || near.has(i)) return; near.set(i, null); createImageBitmap(all[i]).then((b) => { if (near.has(i)) { near.set(i, b); ask(); } else b.close(); }, () => near.delete(i)); }
function picture(x) {
  const i = Math.floor(x), way = p < q ? -1 : 1;
  for (const [j, b] of near) if (Math.abs(j - i) > 12) { b?.close(); near.delete(j); }
  for (let k = 0; k < 9; k++) fetchOne(i + k * way); fetchOne(i + 1); fetchOne(i - way);
  let best = null; for (const [j, b] of near) if (b && (best === null || Math.abs(j - i) < Math.abs(best - i))) best = j;
  return [near.get(best), best === i ? near.get(i + 1) : null, x - i];
}
function draw() {
  const d = Math.min(devicePixelRatio || 1, 2), paperin = soft((q - TURNED + .02) / .15), size = Math.max(W / w, H / h), wide = WIDE * w * size;
  // once all around is paper, a mark that is too large for this window draws back
  const k = size * (1 - (1 - Math.min(1, W * .9 / wide, (H - 170) / (wide * 270 / 460))) * soft((q - .87) / .13));
  g.setTransform(d, 0, 0, d, 0, 0); g.globalAlpha = 1; g.clearRect(0, 0, W, H);
  if (ready) {
    const [a, b, part] = picture(clamp(q / TURNED) * (all.length - 1)), at = [(W - w * k) / 2, (H - h * k) / 2, w * k, h * k];
    if (a) g.drawImage(a, ...at); if (b && part > .02) { g.globalAlpha = part; g.drawImage(b, ...at); }
    g.globalAlpha = 1; const veil = g.createLinearGradient(0, 0, 0, 120); veil.addColorStop(0, "#05080ED9"); veil.addColorStop(.5, "#05080E99"); veil.addColorStop(1, "#05080E00"); g.fillStyle = veil; g.fillRect(0, 0, W, 120);  // words of light pass behind the menu
  }
  if (!paperin) return;
  const m = WIDE * w * k / 460, place = new DOMMatrix([m, 0, 0, m, W / 2 - 230 * m, H / 2 - 135 * m]), around = new Path2D(); around.rect(0, 0, W, H); around.addPath(bars, place); around.addPath(answer, place);
  g.globalAlpha = paperin; g.fillStyle = paper; g.fill(around, "evenodd");
  if (!ready) { g.setTransform(new DOMMatrix([d, 0, 0, d, 0, 0]).multiply(place)); g.fillStyle = "#0B1018"; g.fill(bars); g.fillStyle = "#FFD92E"; g.fill(answer); }  // a slow line: the plain mark
}
function look(now) {
  asked = false; if (calm) { const over = scrollY < H - 68; head.classList.toggle("night", over); head.classList.toggle("down", !over); return; }
  const last = (all.length - 1) / TURNED; p = clamp(scrollY / (box.offsetHeight - H)); if (ready && p < TURNED) p = Math.round(p * last) / last;  // it rests on a picture, not between two
  q += (p - q) * (1 - Math.exp(-Math.min(50, now - then) / 70)); then = now; if (Math.abs(p - q) < 4e-4) q = p;  // softly: a wheel scrolls by jumps
  if (!q || scrollY > box.offsetHeight) ready = all.length > 0;  // the pictures never take the place of the film under the eyes of the visitor
  const over = q < TURNED + .06, covered = ready && q > .05; head.classList.toggle("night", over); head.classList.toggle("down", q > TURNED + .12);
  stage.style.setProperty("--p", q); stage.inert = q > .2; cut.classList.toggle("on", q > 0); if (q) draw();
  if (covered !== live.paused && (covered || stage.querySelector(".halt").ariaPressed !== "true")) { if (covered) live.pause(); else if (q < .05) live.play().catch(() => {}); }
  if (q !== p) ask();
}
function ask() { if (!asked) { asked = true; requestAnimationFrame(look); } }
function size() { W = stage.clientWidth; H = stage.clientHeight; const d = Math.min(devicePixelRatio || 1, 2); cut.width = W * d; cut.height = H * d; q = clamp(scrollY / (box.offsetHeight - H)); ask(); }
addEventListener("scroll", ask, {passive: true}); new ResizeObserver(size).observe(stage); size();
if (!calm && !navigator.connection?.saveData) { const start = () => setTimeout(() => load().then(ask, () => {}), 300); if (document.readyState === "complete") start(); else addEventListener("load", start); }

// ---- how it works: a button goes to its act, and its line says where the film is
const how = document.querySelector(".acts"), film = how.querySelector("video"), acts = [...how.querySelectorAll("[data-from]")].map((b) => ({b, from: +b.dataset.from, to: +b.dataset.to}));
function tell() {
  const t = film.currentTime;
  for (const {b, from, to} of acts) { const on = t >= from && t < to; if (on) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current"); b.style.setProperty("--at", on ? (t - from) / (to - from) : 0); }
  if (!film.paused) requestAnimationFrame(tell);
}
film.addEventListener("playing", tell); film.addEventListener("seeked", () => { film.classList.add("on"); tell(); });
for (const {b, from} of acts) b.onclick = () => { film.preload = "auto"; film.currentTime = from + .01; if (film.paused && !calm && how.querySelector(".halt").ariaPressed !== "true") film.play().catch(() => {}); };
