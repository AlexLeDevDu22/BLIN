// The page /simulation: an AI and a crowd, the lines that the router makes for them, and what speed.js calculates. No AI runs: the words only show the speed.
import {AIS, KEPT, KINDS, cut, network, piece, router} from "./speed.js";
import {galaxy} from "./galaxy.js";

const $ = (id) => document.getElementById(id), calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const make = (tag, set = {}, ...inside) => { const e = Object.assign(document.createElement(tag), set); e.append(...inside); return e; };
const TEXT = `No AI is writing this. These words only appear at the speed that we calculate for one person. Everyone else is answered at the same time, at the same speed, on lines like the one below. When more people come, the router makes more lines. `;
const TOKENS = TEXT.match(/\s*\S{1,6}/g);  // about four letters each, as those of an AI
const MOST = 40;  // machines that the visitor may put on a line
const said = (n) => n >= 10 ? whole(n) : n.toFixed(1), whole = (n) => Math.round(n).toLocaleString("en-US");
const large = (n) => { const [unit, name] = [[1e12, " trillion"], [1e9, " billion"], [1e6, " million"]].find(([u]) => n >= u) ?? [1, ""]; return (+(n / unit).toPrecision(3)).toLocaleString("en-US") + name; };
const round = (n) => n >= 1000 ? +n.toPrecision(3) : n;  // no more figures than a calculation deserves
const plural = (n, one, many = `${one}s`) => `${whole(n)} ${n === 1 ? one : many}`;

// ---- the choices, which the address of the page keeps: #deepseek,10000 for the router's line, #deepseek,b200x8,10000 for the visitor's
const now = {ai: "deepseek", people: 10000, own: null};
function recall() {
  const [ai, ...rest] = location.hash.slice(1).split(","); if (!AIS[ai]) return;
  now.ai = ai; now.own = null;
  for (const x of rest) { const [k, n] = x.split("x"); if (KINDS[k] && +n >= 1) (now.own ??= {})[k] = Math.min(MOST, Math.round(+n)); }
  const people = rest.map(Number).find((n) => n >= 1); if (people) now.people = Math.min(1e5, Math.round(people));
}
recall();
const crew = (own) => Object.keys(KINDS).flatMap((k) => Array(own[k] ?? 0).fill(k)).slice(0, MOST), of = (kinds) => kinds.map((k) => KINDS[k]);
const able = (k) => KINDS[k].lends >= piece(AIS[now.ai]);
const holds = (kinds) => [kinds, kinds.filter(able)].find((some) => some.length && cut(AIS[now.ai], of(some), 1));  // all of them, or those that are not too small
const names = (kinds) => Object.keys(KINDS).filter((k) => kinds.includes(k)).map((k) => `${kinds.filter((x) => x === k).length} ${KINDS[k].name}`).join(" + ");

const ais = $("ais").appendChild(make("div"));
for (const [k, ai] of Object.entries(AIS).sort(([, a], [, b]) => b.params - a.params)) {
  const input = make("input", {type: "radio", name: "ai", value: k, onchange: () => { now.ai = k; now.own = null; show(); }});
  ais.append(make("label", {}, input, make("b", {textContent: ai.name}), make("small", {textContent: ai.params >= 1e12 ? `${+(ai.params / 1e12).toPrecision(3)} trillion` : `${Math.round(ai.params / 1e9)} billion`})));
}
const rows = Object.entries(KINDS).map(([k, m]) => {
  const n = make("output"), step = (d, text) => make("button", {type: "button", textContent: text, ariaLabel: `${d > 0 ? "Add" : "Remove"} one ${m.name}`, onclick: () => { now.own ??= {...chosen}; now.own[k] = (now.own[k] ?? 0) + d; show(); }});
  const less = step(-1, "−"), more = step(1, "+"), row = make("div", {className: "kind", title: `${m.gb} GB of memory`}, make("span", {}, m.name.replace("NVIDIA ", "")), less, n, more);
  $("kinds").append(row); return {k, n, less, more, row};
});
$("people").oninput = (e) => { const n = 10 ** +e.target.value; now.people = +n.toPrecision(n < 100 ? 1 + (n >= 10) : 2); show(); };
$("back").onclick = () => { now.own = null; show(); };
addEventListener("hashchange", () => { recall(); show(); });

// ---- what the router makes of them, and what the visitor changes
let got = null, kinds = [], chosen = {};
function show() {
  const ai = AIS[now.ai], best = router(ai, now.people); chosen = {[best.kind]: best.n};
  const has = crew(now.own ?? chosen), text = names(has); if (text === names(crew(chosen))) now.own = null;
  kinds = holds(has) ?? has; got = kinds.length ? network(ai, of(kinds), now.people) : null;
  history.replaceState(null, "", "#" + [now.ai, ...now.own ? Object.entries(now.own).filter(([, n]) => n).map(([k, n]) => `${k}x${n}`) : [], now.people].join());
  for (const i of document.querySelectorAll("#ais input")) i.checked = i.value === now.ai;
  for (const {k, n, less, more, row} of rows) { const own = has.filter((x) => x === k).length; n.textContent = own; less.disabled = !own; more.disabled = has.length >= MOST; row.classList.toggle("in", own > 0); }
  const v = Math.log10(now.people); if (document.activeElement !== $("people")) $("people").value = v; $("people").style.setProperty("--v", `${v / 5 * 100}%`); $("o-people").textContent = whole(now.people); $("people").ariaValueText = whole(now.people);
  $("result").classList.toggle("short", !got); $("back").hidden = !now.own;
  $("crew").textContent = has.length ? `${now.own ? "Your line" : "The line that the router makes"}: ${text}` : "No machine on this line";
  $("hint").textContent = now.own ? compare(ai, has, network(ai, of(crew(chosen)), now.people)) : `The smallest machines that are fast enough, and the fewest. ${kinds.length > 1 ? "A token crosses them all." : "One holds the whole AI."} Add one and see.`;
  if (got) {
    $("each").replaceChildren(make("b", {textContent: `${said(got.each)} tokens per second`}), " for each person");
    $("network").replaceChildren(make("b", {textContent: plural(now.people, "person", "people")}), " answered at once by ", make("b", {textContent: plural(got.lines, "line")}), ", ", make("b", {textContent: plural(got.machines, "machine")}), ". ", make("b", {textContent: large(got.total * 86400 * KEPT)}), " tokens a day.");
  } else { $("each").replaceChildren("No answer"); $("network").textContent = "This line does not hold the AI: it cannot answer."; }
  people(); size(); if (calm) { shown = got?.total ?? 0; count(0); $("answer").textContent = got ? TEXT : ""; draw(0); stars(9000, 1); }
}
/** What the visitor's line changes, next to the router's. */
function compare(ai, has, router) {
  const small = [...new Set(has.filter((k) => !able(k)))].map((k) => KINDS[k].name).join(" and ");
  if (!got) {
    const missing = ai.experts + ai.rest - of(has.filter(able)).reduce((s, m) => s + m.lends, 0);
    return missing > 0 ? `${ai.name} weighs ${whole(ai.experts + ai.rest)} GB, and ${whole(Math.max(1, missing))} GB are missing.${small ? ` ${small}: too small for a piece of it.` : ""}` : "Its layers cannot be shared out between these machines. Add one, or a larger one.";
  }
  const figures = `Against the router's line: ${said(got.each)} tokens per second for each person instead of ${said(router.each)}, and room for ${plural(got.most, "person", "people")} on a line instead of ${whole(router.most)}. `;
  const faster = got.each > router.each * 1.02, roomier = got.most > router.most, larger = of(kinds).some((m) => m.lends > KINDS[Object.keys(chosen)[0]].lends);
  return figures + (small && kinds.length < has.length ? `${small}: too small for a piece of this AI.` : kinds.length > crew(chosen).length && !faster && roomier ? "More machines make room for more people, not faster answers. To stay fast, the router puts them on another line." : faster && larger ? "Larger machines are faster. The router keeps them for the AIs that need them." : got.machines > router.machines ? `The network would need ${whole(got.machines - router.machines)} more machines for the same crowd.` : "The router looks for smaller machines, or faster answers.");
}

// ---- everyone's tokens in a second, and one person's answer at its true speed
let written = 0, owed = 0, shown = 0;
const answer = $("answer").appendChild(make("span")), total = $("total").querySelector("b");
function count(dt) { const to = got?.total ?? 0; shown += (to - shown) * Math.min(1, dt * 7); if (Math.abs(to - shown) < Math.max(0.05, to * 0.002)) shown = to; const text = shown ? said(round(shown)) : "0"; if (total.textContent !== text) total.textContent = text; }
function write(dt) {
  owed = Math.min(owed + dt * got.each, 40);
  for (; owed >= 1; owed--) { answer.append(written && written % TOKENS.length === 0 ? " " : "", TOKENS[written++ % TOKENS.length]); while (answer.childNodes.length > 260) answer.firstChild.remove(); }
}

// ---- everyone: a light for each person, behind the page
const sky = $("crowd").querySelector("canvas"), crowd = galaxy(sky, calm);
function people() {
  crowd?.set(got ? now.people : 0, got ? now.people / got.lines : 1);
  $("everyone").textContent = !got || !crowd ? "" : now.people === 1 ? "This light is the one person who asks." : got.lines === 1 ? "Each light is a person. One line answers them all." : "Each light is a person. Each cluster is a line of machines.";
}
function stars(t, dt) { if (!crowd) return; const a = sky.getBoundingClientRect(), b = $("crowd").getBoundingClientRect(); crowd.draw(t, dt, {x: b.x - a.x + b.width / 2, y: b.y - a.y + b.height * 0.46, half: Math.min(b.width * 0.56, b.height * 1.9), high: b.y - a.y, low: b.y - a.y + b.height - 24}); }

// ---- the line: each layer is a sheet of glass, each machine holds some of them, and the words are a light that goes through them all
const LOOP = 5200, WAKE = 0.16, DYE = [[255, 143, 84], [240, 120, 170], [160, 125, 250], [79, 189, 247]];  // ms that a light takes to cross the drawing; the part of it that it leaves lit; the colours along the line
const canvas = $("trip").querySelector("canvas"), g = canvas.getContext("2d"), sign = getComputedStyle(document.documentElement).getPropertyValue("--sign");
let boxes = [], sheets = [], still = null, bright = null, tall = 0, lean = 0;
const dye = (k) => { const x = Math.min(0.999, k) * (DYE.length - 1), i = Math.floor(x); return DYE[i].map((v, c) => Math.round(v + (DYE[i + 1][c] - v) * (x - i))); };
const wave = (x, t) => tall / 2 + 12 + Math.sin(x / 95 - t / 900) * tall * 0.09;
function sheet(c, {x, w}) { c.beginPath(); c.moveTo(x, lean + 4); c.lineTo(x + w, 4); c.lineTo(x + w, tall - lean); c.lineTo(x, tall); c.closePath(); }
function layer(paint) { const e = make("canvas", {width: canvas.width, height: canvas.height}), c = e.getContext("2d"); c.scale(canvas.width / canvas.clientWidth, canvas.width / canvas.clientWidth); paint(c); return e; }
function size() {
  const w = canvas.clientWidth, h = canvas.clientHeight, dpr = Math.min(devicePixelRatio || 1, 2), n = kinds.length; canvas.width = w * dpr; canvas.height = h * dpr; boxes = []; sheets = []; tall = h - 26; lean = tall * 0.2; still = null; if (!w || !h || !n) return;
  const ai = AIS[now.ai], layers = got?.layers ?? kinds.map((k) => Math.max(1, Math.min(ai.layers, Math.floor(KINDS[k].lends / ((ai.experts + ai.rest) / ai.layers))))), sum = got ? ai.layers : Math.max(ai.layers, layers.reduce((s, x) => s + x, 0));
  const gap = n > 1 ? Math.min(34, w * 0.3 / (n - 1)) : 0, one = (w - gap * (n - 1)) / (sum + n * 0.6); let x = 0;
  layers.forEach((many, i) => { boxes.push({x, w: (many + 0.6) * one, layers: many}); for (let l = 0; l < many; l++) sheets.push({x: x + l * one, w: Math.max(2, one * 1.5), c: dye(x / w + l * one / w), first: l === 0}); x += (many + 0.6) * one + gap; });
  const glass = (c, top, low, edge) => { for (const s of sheets) { const f = c.createLinearGradient(0, 0, 0, tall), rgb = s.c.join(); f.addColorStop(0, `rgba(${rgb},${top})`); f.addColorStop(1, `rgba(${rgb},${low})`); c.fillStyle = f; sheet(c, s); c.fill(); c.strokeStyle = `rgba(${rgb},${edge})`; c.lineWidth = 1; c.stroke(); } };
  still = layer((c) => { if (got) glass(c, 0.34, 0.06, 0.55); else glass(c, 0.1, 0.02, 0.2); c.font = `700 14px ${sign}`; c.fillStyle = "#A9B9CE"; c.textAlign = "center"; if (got && n < 30) for (const b of boxes) c.fillText(b.layers + (b.w > 74 ? " layers" : ""), b.x + b.w / 2, h - 5); });
  bright = layer((c) => glass(c, 0.95, 0.5, 1));
}
function draw(t) {
  const w = canvas.clientWidth, h = canvas.clientHeight, d = canvas.width / w; g.setTransform(d, 0, 0, d, 0, 0); g.globalCompositeOperation = "source-over"; g.clearRect(0, 0, w, h); if (!still) return;
  g.drawImage(still, 0, 0, w, h); if (!got || calm) return;
  const waves = Math.max(1, Math.min(3, kinds.length, Math.round(got.pass / got.slowest))); g.globalCompositeOperation = "lighter"; g.lineCap = "round";
  for (let i = 0; i < waves; i++) {
    const head = ((t / LOOP + i / waves) % 1) * (1 + WAKE) * w, lit = (x) => { const back = (head - x) / (WAKE * w); return back < 0 || back > 1 ? 0 : (1 - back) ** 2; };
    for (const s of sheets) { const a = lit(s.x); if (a > 0.02) { g.globalAlpha = a * 0.6; g.drawImage(bright, s.x * d, 0, s.w * d, canvas.height, s.x, 0, s.w, h); } }
    for (let j = 0; j < 26; j++) {  // the thread of light, that thins out behind
      const x1 = head - j * WAKE * w / 26, x0 = x1 - WAKE * w / 26, a = (1 - j / 26) ** 1.6; if (x0 > w || x1 < 0) continue;
      for (const [wide, much] of [[16, 0.1], [7, 0.25], [2.4, 1]]) { g.globalAlpha = a * much; g.strokeStyle = wide < 3 ? "#FFF3D6" : "#EDBE4F"; g.lineWidth = wide * (0.4 + 0.6 * a); g.beginPath(); g.moveTo(x0, wave(x0, t)); g.lineTo(x1, wave(x1, t)); g.stroke(); }
    }
    const y = wave(head, t), halo = g.createRadialGradient(head, y, 0, head, y, 44); halo.addColorStop(0, "rgba(255,226,150,.9)"); halo.addColorStop(0.2, "rgba(237,190,79,.35)"); halo.addColorStop(1, "rgba(237,190,79,0)"); g.globalAlpha = 1; g.fillStyle = halo; g.fillRect(head - 44, y - 44, 88, 88);
  }
  g.globalAlpha = 1;
}

let last = 0;
function tick(t) {
  const dt = Math.min(0.25, (t - last) / 1000); last = t; count(dt);
  if (got) write(dt); stars(t, dt); draw(t); requestAnimationFrame(tick);
}
new ResizeObserver(() => { size(); if (calm) { draw(0); stars(9000, 1); } }).observe($("result"));
show(); ais.scrollLeft = document.querySelector("#ais :checked").parentNode.offsetLeft - 20;  // on a phone, the AIs are a row that scrolls
if (!calm) requestAnimationFrame(tick);
