// The page /simulation: what the visitor builds, and the speed that speed.js calculates for it. No AI runs: the words only show the speed.
import {AIS, KEPT, KINDS, PLACES, cut, line, piece} from "./speed.js";

const $ = (id) => document.getElementById(id), calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const make = (tag, set = {}, ...inside) => { const e = Object.assign(document.createElement(tag), set); e.append(...inside); return e; };
const TEXT = `No AI is writing this. These words only appear at the speed that we calculate for the line you built. Take machines away until the AI no longer fits, and they stop. Move the machines closer and they speed up, because a word crosses every machine of the line, and the cables between them have a length. Let more people in: the machines compute their words together, each person waits a little longer, and the line writes much more in all. `;
const TOKENS = TEXT.match(/\s*\S{1,6}/g);  // about four letters each, as those of an AI
const color = Object.fromEntries(Object.keys(KINDS).map((k) => [k, getComputedStyle(document.body.appendChild(make("i", {className: k, hidden: true}))).getPropertyValue("--kind")]));
const START = {kimi: {b200: 12}, deepseek: {b200: 8}, glm: {h200: 7}, flash: {h200: 3}, qwen: {gaming: 10}, oss: {gaming: 3}};  // a line for each AI, to begin with
const said = (n) => n >= 100 ? Math.round(n).toLocaleString("en-US") : n.toFixed(n < 10 ? 1 : 0), whole = (n) => Math.round(n).toLocaleString("en-US");
const large = (n) => { const [unit, name] = [[1e12, " trillion"], [1e9, " billion"], [1e6, " million"]].find(([u]) => n >= u) ?? [1, ""]; return (+(n / unit).toPrecision(3)).toLocaleString("en-US") + name; };
const round = (n) => +n.toPrecision(n < 20 ? 2 : 1 + (n >= 100)), plural = (n, one) => `${whole(n)} ${one}${n === 1 ? "" : "s"}`;

// ---- the choices, which the address of the page keeps: #deepseek,b200x8,city,16,1000
const now = {ai: "deepseek", crew: {...START.deepseek}, place: "city", people: 16, lines: 1000};
function recall() {
  const [ai, ...rest] = location.hash.slice(1).split(","); if (!AIS[ai]) return;
  now.ai = ai; now.crew = {}; const numbers = [];
  for (const x of rest) { const [k, n] = x.split("x"); if (KINDS[k]) now.crew[k] = Math.min(AIS[ai].pieces.length, Math.max(0, Math.round(+n) || 0)); else if (PLACES[x]) now.place = x; else if (+x >= 1) numbers.push(+x); }
  if (!Object.keys(now.crew).length) now.crew = {...START[ai]};
  now.people = Math.min(1000, Math.round(numbers[0] ?? now.people)); now.lines = Math.min(10000, Math.round(numbers[1] ?? now.lines));
}
recall();
const crew = () => Object.keys(KINDS).flatMap((k) => Array(now.crew[k] ?? 0).fill(k)), of = (kinds) => kinds.map((k) => KINDS[k]);
const able = (k) => KINDS[k].lends >= piece(AIS[now.ai]);
const holds = (kinds) => [kinds, kinds.filter(able)].find((some) => some.length && cut(AIS[now.ai], of(some), 1));  // all of them, or those that are not too small

const ais = $("ais").appendChild(make("div"));
for (const [k, ai] of Object.entries(AIS)) {
  const input = make("input", {type: "radio", name: "ai", value: k, checked: k === now.ai, onchange: () => { now.ai = k; now.crew = {...START[k]}; show(); }});
  ais.append(make("label", {}, input, make("b", {textContent: ai.name}), make("small", {textContent: ai.params >= 1e12 ? `${(ai.params / 1e12).toFixed(ai.params % 1e11 > 2e10 ? 2 : 1)} trillion` : `${Math.round(ai.params / 1e9)} billion`})));
}
const rows = Object.entries(KINDS).map(([k, m]) => {
  const n = make("output"), step = (d, text) => make("button", {type: "button", textContent: text, ariaLabel: `${d > 0 ? "Add" : "Remove"} one ${m.name}`, onclick: () => { now.crew[k] = (now.crew[k] ?? 0) + d; show(); }});
  const less = step(-1, "−"), more = step(1, "+"), row = make("div", {className: `kind ${k}`}, make("i"), make("span", {}, m.name, make("small", {textContent: `${m.gb} GB`})), make("div", {}, less, n, more));
  $("kinds").append(row); return {k, n, less, more, row};
});
$("places").append(make("div", {}, ...Object.entries(PLACES).map(([k, p]) => make("label", {}, make("input", {type: "radio", name: "place", value: k, checked: k === now.place, onchange: () => { now.place = k; show(); }}), p.name))));
$("people").oninput = (e) => { now.people = round(2 ** +e.target.value); show(); };
$("lines").oninput = (e) => { now.lines = round(10 ** +e.target.value); show(); };
$("complete").onclick = () => {  // more of the machines that it has, until they hold the AI
  const most = Object.keys(KINDS).filter((k) => holds(Array(AIS[now.ai].pieces.length).fill(k))).sort((a, b) => (now.crew[b] ?? 0) - (now.crew[a] ?? 0))[0];
  while (!holds(crew()) && crew().length < AIS[now.ai].pieces.length) now.crew[most] = (now.crew[most] ?? 0) + 1;
  if (!holds(crew())) now.crew = {...START[now.ai]};
  show();
};
addEventListener("hashchange", () => { recall(); show(); });

// ---- what they give
let got = null, kinds = [];
function show() {
  const ai = AIS[now.ai]; const has = crew(); kinds = holds(has) ?? has; got = line(ai, of(kinds), PLACES[now.place], now.people);
  const small = [...new Set(has.filter((k) => !able(k) && (!got || kinds.length < has.length)))].map((k) => KINDS[k].name).join(" and "), idle = small && `${small}: too small for a piece of this AI (${whole(piece(ai))} GB), it serves another one. `;
  history.replaceState(null, "", "#" + [now.ai, ...Object.entries(now.crew).filter(([, n]) => n).map(([k, n]) => `${k}x${n}`), now.place, now.people, now.lines].join());
  for (const i of document.querySelectorAll("#ais input, #places input")) i.checked = i.value === now.ai || i.value === now.place;
  for (const {k, n, less, more, row} of rows) { const own = now.crew[k] ?? 0; n.textContent = own; less.disabled = !own; more.disabled = has.length >= ai.pieces.length; row.classList.toggle("in", own > 0); }
  for (const [id, base, top] of [["people", 2, 10], ["lines", 10, 4]]) { const v = Math.log(now[id]) / Math.log(base); if (document.activeElement !== $(id)) $(id).value = v; $(id).style.setProperty("--v", `${v / top * 100}%`); $(`o-${id}`).textContent = whole(now[id]); }
  $("result").classList.toggle("short", !got); $("complete").hidden = Boolean(got);
  $("each").querySelector("b").textContent = got ? said(got.each) : "0";
  if (!got) {
    const missing = ai.experts + ai.rest - of(kinds.filter(able)).reduce((s, m) => s + m.lends, 0);
    $("said").replaceChildren(make("b", {textContent: `${ai.name} weighs ${whole(ai.experts + ai.rest)} GB. `}), idle, missing > 0 ? `${whole(missing)} GB are missing: it does not wake up.` : "Its layers cannot be shared out between these machines: one more, or a larger one, would do.");
  } else {
    const slow = Math.max(1, round(LOOP / got.pass)), one = kinds.length === 1;
    $("said").replaceChildren(make("b", {textContent: one ? `One machine is enough: a token goes to it and back in ${said(got.pass)} ms. ` : `A token crosses ${kinds.length} machines in ${said(got.pass)} ms. `}),
      idle, `Each block is a machine, as tall as the layers it holds, and as wide as the time it takes. ${calm ? "" : `${got.drafts ? "The AI guesses its next words, then checks them all in one trip. " : ""}Slowed down ${whole(slow)} times.`}`);
    const wait = now.people - got.served;
    $("everyone").replaceChildren(make("b", {textContent: `${plural(got.served, "person").replace("persons", "people")} at once, ${said(got.all)} tokens per second in all. `}), wait > 0 ? `${whole(wait)} more wait for a place: the memory of this line is full.` : `To a question of 400 words, the answer starts after ${(got.first / 1000).toFixed(1)} s.`);
    $("network").textContent = now.lines === 1 ? `${plural(kinds.length, "machine")}, one line.` : `${whole(now.lines)} lines, ${whole(now.lines * kinds.length)} machines.`;
    $("all").textContent = large(got.all * now.lines); $("day").textContent = large(got.all * now.lines * 86400 * KEPT); $("served").textContent = whole(got.served * now.lines);
  }
  people(); size(); if (calm) { $("answer").textContent = TEXT; draw(0); }
}

// ---- one person's answer, at its true speed
let written = 0, owed = 0;
const answer = $("answer").appendChild(make("span"));
function write(dt) {
  owed = Math.min(owed + dt * got.each, 40);
  for (; owed >= 1; owed--) { answer.append(written && written % TOKENS.length === 0 ? " " : "", TOKENS[written++ % TOKENS.length]); while (answer.childNodes.length > 520) answer.firstChild.remove(); }
}

// ---- everyone's answers, small, at the same speed: each token is a dash. Only the new ones are drawn
const all = $("crowd").querySelector("canvas"), dashes = all.getContext("2d"), LONG = 150;  // tokens of an answer
let cells = [], grid = {};
function people() {
  const w = all.clientWidth, h = all.clientHeight, dpr = Math.min(devicePixelRatio || 1, 2), n = got ? Math.max(got.served, Math.min(now.people, 1000)) : 0;
  all.width = w * dpr; all.height = h * dpr; dashes.setTransform(dpr, 0, 0, dpr, 0, 0); if (!n) { cells = []; return; }
  let cols = Math.max(1, Math.round(Math.sqrt(n * w / h / 1.6))); cols = Math.min(cols, n); const lines = Math.ceil(n / cols), cw = w / cols, ch = Math.min(h / lines, 74), gap = Math.min(10, cw * 0.14);
  const row = Math.max(1.6, Math.min(7, (ch - gap) / Math.ceil(Math.sqrt(LONG * 5 * (ch - gap) / (cw - gap) / 2)))); grid = {row, thick: Math.max(1, row * 0.42), one: Math.max(1.4, (cw - gap) * Math.floor((ch - gap) / row) / LONG * 0.92)};
  const old = cells; cells = [...Array(n).keys()].map((i) => ({x: i % cols * cw, y: Math.floor(i / cols) * ch, w: cw - gap, h: ch - gap, n: 0, to: old[i]?.to ?? (i * 0.618 % 1) * LONG, at: 0, r: 0, waits: i >= got.served}));
  for (const c of cells) if (c.waits) { dashes.fillStyle = "#13233A"; dashes.fillRect(c.x, c.y, c.w, Math.max(1, c.h)); }
}
const width = (n) => grid.one * (0.45 + 0.9 * (Math.abs(Math.sin(n * 12.9898) * 43758.5453) % 1));
function dash(c) {
  const w = Math.min(width(c.n), c.w); if (c.at + w > c.w) { c.at = 0; c.r++; }
  if ((c.r + 1) * grid.row > c.h + 0.5 || c.n >= LONG) { dashes.clearRect(c.x - 0.5, c.y - 0.5, c.w + 1, c.h + 1); c.r = c.at = c.n = 0; c.to %= 1; return; }
  dashes.fillStyle = c === cells[0] ? "#EDBE4F" : "#8FA5C2"; dashes.fillRect(c.x + c.at, c.y + c.r * grid.row, Math.max(0.8, w - grid.thick * 0.7), grid.thick); c.at += w; c.n++;
}
function everyone(dt) { for (const c of cells) if (!c.waits) { c.to += dt * got.each; while (c.n < Math.floor(c.to)) { const n = c.n; dash(c); if (c.n <= n) break; } } }

// ---- the line: a block for each machine, as wide as its time, the road between two of them as long as the cable takes
const LOOP = 4200;  // ms that a token takes to cross the drawing
const canvas = $("trip").querySelector("canvas"), g = canvas.getContext("2d");
let blocks = [], ground = 0;
function size() {
  const w = canvas.clientWidth, h = canvas.clientHeight, dpr = Math.min(devicePixelRatio || 1, 2), ai = AIS[now.ai]; canvas.width = w * dpr; canvas.height = h * dpr; g.setTransform(dpr, 0, 0, dpr, 0, 0);
  const n = kinds.length, layers = got?.layers ?? kinds.map((k) => able(k) ? Math.min(ai.layers, Math.floor(KINDS[k].lends / ((ai.experts + ai.rest) / ai.layers))) : 0), top = Math.max(...layers, 1), stages = got?.stages ?? kinds.map(() => 1), cable = got ? Math.max(0, (got.pass - stages.reduce((s, x) => s + x, 0)) / n) : 1;
  const least = Math.min(7, w / n / 2.2), scale = (w - least * n) / (stages.reduce((s, x) => s + x, 0) + cable * n), wide = 170; ground = h - 34; let x = 0;
  blocks = kinds.map((k, i) => { const b = {k, x, w: Math.min(wide, least + stages[i] * scale), layers: layers[i], h: (ground - 34) * Math.max(0.05, layers[i] / top)}; x += least + (stages[i] + cable) * scale; return b; });
  const end = blocks.at(-1); if (end) { const spare = (w - (end.x + end.w)) / Math.max(1, n - 1 || 1), room = n === 1 ? (w - end.w) / 2 : 0; blocks.forEach((b, i) => { b.x += n === 1 ? room : spare * i; }); }
}
function path(s) {  // where a token is, s going from 0 to 1 along the line: up its machine, then over to the next one
  const n = blocks.length, i = Math.min(n - 1, Math.floor(s * n)), f = s * n - i, b = blocks[i], next = blocks[i + 1], up = 0.55;
  if (f < up || !next) return [b.x + b.w / 2, ground - (b.h + 6) * Math.min(1, f / up)];
  const k = (f - up) / (1 - up), from = [b.x + b.w / 2, ground - b.h - 6], to = [next.x + next.w / 2, ground];
  return [from[0] + (to[0] - from[0]) * k, from[1] + (to[1] - from[1]) * k * k - Math.sin(k * Math.PI) * 16];
}
function draw(t) {
  const w = canvas.clientWidth, h = canvas.clientHeight; g.clearRect(0, 0, w, h); g.fillStyle = "#1B2F4B"; g.fillRect(0, ground + 1, w, 2); g.textAlign = "center";
  let from = 0;
  blocks.forEach((b, i) => {
    const slab = b.h / b.layers, space = slab > 3.4 ? 1 : 0; g.fillStyle = color[b.k]; g.globalAlpha = got ? 0.85 : 0.3;
    if (space) for (let l = 0; l < b.layers; l++) g.fillRect(b.x, ground - (l + 1) * slab + space, b.w, slab - space); else g.fillRect(b.x, ground - b.h, b.w, b.h);
    g.globalAlpha = 1;
    if (b.k !== blocks[i + 1]?.k) {  // the name of the machines, once for all those of a kind
      const a = blocks[from], mid = (a.x + b.x + b.w) / 2, many = i - from + 1, text = many > 1 ? `${many} × ${KINDS[b.k].name}` : KINDS[b.k].name; from = i + 1;
      g.font = `700 15px ${getSign}`; const half = g.measureText(text).width / 2; if (half * 2 < b.x + b.w - a.x + 60 || blocks[0].k === blocks.at(-1).k) { g.fillStyle = color[b.k]; g.fillText(text, Math.min(w - half, Math.max(half, mid)), ground + 24); }
    }
  });
  if (got && !calm) tokens(t);
  g.font = `700 15px ${getSign}`; g.fillStyle = "#E8EEF5"; if (blocks.length < 26) for (const b of blocks) g.fillText(b.layers, b.x + b.w / 2, ground - b.h - 13);
}
function tokens(t) {
  const n = Math.max(1, Math.min(blocks.length * 2, Math.round(Math.min(now.people, got.pass / got.slowest))));  // groups of tokens under way
  for (let i = 0; i < n; i++) for (let j = 0; j < 7; j++) {
    const s = (t / LOOP + i / n) % 1 - j * 0.1 / blocks.length; if (s < 0) continue;
    const [x, y] = path(s); g.globalAlpha = (1 - j / 7) ** 1.5; g.fillStyle = "#EDBE4F"; g.beginPath(); g.arc(x, y, (n > 12 ? 4 : 6) * (1 - j * 0.09), 0, 7); g.fill();
  }
  g.globalAlpha = 1;
}
const getSign = getComputedStyle(document.documentElement).getPropertyValue("--sign");

let last = 0;
function tick(t) {
  const dt = Math.min(0.25, (t - last) / 1000); last = t;
  if (got) { write(dt); everyone(dt); } draw(t); requestAnimationFrame(tick);
}
addEventListener("resize", () => { people(); size(); if (calm) draw(0); });
show(); if (!calm) requestAnimationFrame(tick);
