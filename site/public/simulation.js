// The page /simulation: an AI and a crowd, the lines that the router makes for them, and what speed.js calculates. No AI runs: the words only show the speed.
import {AIS, KEPT, KINDS, cut, network, piece, router} from "./speed.js";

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
  const less = step(-1, "−"), more = step(1, "+"), row = make("div", {className: "kind"}, make("span", {}, m.name.replace("NVIDIA ", ""), make("small", {textContent: `${m.gb} GB`})), less, n, more);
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
  people(); size(); if (calm) { shown = got?.total ?? 0; count(0); $("answer").textContent = got ? TEXT : ""; draw(0); }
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

// ---- everyone's answers, small, at the same speed: each token is a dash. Only the new ones are drawn
const all = $("crowd").querySelector("canvas"), dashes = all.getContext("2d"), LONG = 150;  // tokens of an answer
let cells = [], grid = {};
function people() {
  const w = all.clientWidth, h = all.clientHeight, dpr = Math.min(devicePixelRatio || 1, 2); let n = got ? Math.min(now.people, Math.floor(w * h / 760)) : 0;
  all.width = w * dpr; all.height = h * dpr; dashes.setTransform(dpr, 0, 0, dpr, 0, 0); if (!n) { cells = []; $("everyone").textContent = ""; return; }
  let cols = Math.min(n, Math.max(1, Math.round(Math.sqrt(n * w / h / 1.5)))); if (n < now.people) n = cols * Math.floor(n / cols);
  const lines = Math.ceil(n / cols), cw = Math.min(w / cols, 260), ch = Math.min(h / lines, 150), gap = Math.min(14, cw * 0.16), pad = Math.min(10, cw * 0.09);
  const row = Math.max(1.8, Math.min(8, (ch - gap - pad * 2) / Math.ceil(Math.sqrt(LONG * 5 * (ch - gap) / (cw - gap) / 2)))); grid = {row, thick: Math.max(1, row * 0.42), one: Math.max(1.4, (cw - gap - pad * 2) * Math.floor((ch - gap - pad * 2) / row) / LONG * 0.92)};
  const fit = Math.min(LONG, 0.95 * Math.floor((ch - gap - pad * 2) / row) * (cw - gap - pad * 2) / grid.one / 0.9), old = cells;
  cells = [...Array(n).keys()].map((i) => ({x: i % cols * cw + pad, y: Math.floor(i / cols) * ch + pad, w: cw - gap - pad * 2, h: ch - gap - pad * 2, pad, n: 0, to: old[i]?.to < fit ? old[i].to : (i * 0.618 % 1) * fit, at: 0, r: 0}));
  cells.forEach(page); for (const c of cells) while (c.n < Math.floor(c.to)) { const n = c.n; dash(c); if (c.n <= n) break; }
  $("everyone").textContent = now.people === 1 ? "The page of the one person who asks, written at its true speed." : `Each page is a person, answered at the true speed.${n < now.people ? ` ${whole(n)} of the ${whole(now.people)} fit here.` : ""}`;
}
function page(c) { dashes.clearRect(c.x - c.pad - 0.5, c.y - c.pad - 0.5, c.w + c.pad * 2 + 1, c.h + c.pad * 2 + 1); dashes.fillStyle = c === cells[0] ? "#33301F" : "#101E33"; dashes.beginPath(); dashes.roundRect(c.x - c.pad, c.y - c.pad, c.w + c.pad * 2, c.h + c.pad * 2, Math.min(7, c.pad)); dashes.fill(); }
const width = (n) => grid.one * (0.45 + 0.9 * (Math.abs(Math.sin(n * 12.9898) * 43758.5453) % 1));
function dash(c) {
  const w = Math.min(width(c.n), c.w); if (c.at + w > c.w) { c.at = 0; c.r++; }
  if ((c.r + 1) * grid.row > c.h + 0.5 || c.n >= LONG) { page(c); c.r = c.at = c.n = 0; c.to %= 1; return; }
  dashes.fillStyle = c === cells[0] ? "#EDBE4F" : "#8FA5C2"; dashes.fillRect(c.x + c.at, c.y + c.r * grid.row, Math.max(0.8, w - grid.thick * 0.7), grid.thick); c.at += w; c.n++;
}
function everyone(dt) { for (const c of cells) { c.to += dt * got.each; while (c.n < Math.floor(c.to)) { const n = c.n; dash(c); if (c.n <= n) break; } } }

// ---- the line: the AI is a row of layers, each machine holds some of them, and a wave of light is the words that cross them all
const LOOP = 5200, WAKE = 0.13;  // ms that a wave takes to cross the drawing; the part of it that it leaves lit
const canvas = $("trip").querySelector("canvas"), g = canvas.getContext("2d"), sign = getComputedStyle(document.documentElement).getPropertyValue("--sign");
let boxes = [], bars = [], still = null, tall = 0;
function size() {
  const w = canvas.clientWidth, h = canvas.clientHeight, dpr = Math.min(devicePixelRatio || 1, 2), n = kinds.length; canvas.width = w * dpr; canvas.height = h * dpr; boxes = []; bars = []; tall = h - 28;
  const ai = AIS[now.ai], layers = got?.layers ?? kinds.map((k) => Math.max(1, Math.min(ai.layers, Math.floor(KINDS[k].lends / ((ai.experts + ai.rest) / ai.layers))))), sum = got ? ai.layers : Math.max(ai.layers, layers.reduce((s, x) => s + x, 0));
  const gap = n > 1 ? Math.min(30, w * 0.24 / (n - 1)) : 0, edge = Math.min(9, w / n * 0.1), one = (w - gap * (n - 1) - edge * 2 * n) / sum; let x = 0;
  kinds.forEach((k, i) => {
    const b = {k, x, w: layers[i] * one + edge * 2, layers: layers[i]}; boxes.push(b);
    for (let l = 0; l < layers[i]; l++) bars.push({x: x + edge + l * one + one * 0.16, w: Math.max(1, one * 0.68)});
    x += b.w + gap;
  });
  g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h); g.textAlign = "center"; g.lineWidth = 1;
  boxes.forEach((b, i) => {
    const next = boxes[i + 1]; if (next) { g.fillStyle = "#2B4569"; g.fillRect(b.x + b.w, tall / 2 - 1, next.x - b.x - b.w, 2); }
    g.fillStyle = "#0F1D31"; g.strokeStyle = "#2B4569"; g.beginPath(); g.roundRect(b.x + 0.5, 0.5, b.w - 1, tall - 1, Math.min(10, b.w / 4)); g.fill(); g.stroke();
  });
  g.fillStyle = got ? "#34557F" : "#22344E"; for (const b of bars) g.fillRect(b.x, 12, b.w, tall - 24);
  g.font = `700 15px ${sign}`; g.fillStyle = "#A9B9CE"; const word = boxes[0]?.w > 74 ? " layers" : "";
  if (got && n < 30) for (const b of boxes) g.fillText(b.layers + word, b.x + b.w / 2, h - 7);
  still = make("canvas", {width: canvas.width, height: canvas.height}); if (still.width && still.height) still.getContext("2d").drawImage(canvas, 0, 0);
}
function draw(t) {
  const w = canvas.clientWidth, h = canvas.clientHeight; if (!still?.width || !still.height) return;
  g.clearRect(0, 0, w, h); g.drawImage(still, 0, 0, w, h); if (!got || calm) return;
  const waves = Math.max(1, Math.min(4, kinds.length, Math.round(got.pass / got.slowest)));
  for (let i = 0; i < waves; i++) {
    const head = ((t / LOOP + i / waves) % 1) * (1 + WAKE) * w, lit = (x) => { const back = (head - x) / (WAKE * w); return back < 0 || back > 1 ? 0 : (1 - back) ** 2; };
    for (const b of bars) { const a = lit(b.x); if (a > 0.01) { g.globalAlpha = a; g.fillStyle = "#EDBE4F"; g.fillRect(b.x, 12, b.w, tall - 24); } }
    boxes.forEach((b, j) => { const next = boxes[j + 1], a = next && lit(b.x + b.w); if (a > 0.01) { g.globalAlpha = a; g.fillStyle = "#F8D683"; g.fillRect(b.x + b.w, tall / 2 - 1.5, Math.min(next.x, head) - b.x - b.w, 3); } });
  }
  g.globalAlpha = 1;
}

let last = 0;
function tick(t) {
  const dt = Math.min(0.25, (t - last) / 1000); last = t; count(dt);
  if (got) { write(dt); everyone(dt); } draw(t); requestAnimationFrame(tick);
}
new ResizeObserver(() => { people(); size(); if (calm) draw(0); }).observe($("result"));
show(); ais.scrollLeft = document.querySelector("#ais :checked").parentNode.offsetLeft - 20;  // on a phone, the AIs are a row that scrolls
if (!calm) requestAnimationFrame(tick);
