// The page /simulation: an AI and a crowd, the lines that the router makes for them, and what speed.js calculates. No AI runs: the words only show the speed.
import {AIS, KEPT, KINDS, apart, cut, network, piece, router} from "./speed.js";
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
  ais.append(make("label", {}, input, make("b", {textContent: ai.name}, ...ai.fresh ? [make("em", {textContent: "new", title: `${ai.by}, ${ai.fresh}`})] : []), make("small", {textContent: ai.params >= 1e12 ? `${+(ai.params / 1e12).toPrecision(3)} trillion` : `${Math.round(ai.params / 1e9)} billion`})));
}
const change = (k, d) => { now.own ??= {...chosen}; now.own[k] = (now.own[k] ?? 0) + d; show(); };
const rows = Object.entries(KINDS).map(([k, m]) => {
  const n = make("output"), step = (d, text) => make("button", {type: "button", textContent: text, ariaLabel: `${d > 0 ? "Add" : "Remove"} one ${m.name}`, onclick: () => change(k, d)});
  const more = step(1, "+"), row = make("div", {className: "kind"}, step(-1, "−"), n, more, make("span", {}, m.name, make("small", {textContent: `${m.gb} GB of memory`})));
  $("another").before(row); $("another").append(make("option", {value: k, textContent: `${m.name}, ${m.gb} GB`})); return {k, n, more, row};
});
$("another").onchange = (e) => { const k = e.target.value; e.target.value = ""; change(k, 1); };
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
  for (const {k, n, more, row} of rows) { const own = has.filter((x) => x === k).length; n.textContent = own; more.disabled = has.length >= MOST; row.hidden = !own; $("another").querySelector(`[value=${k}]`).hidden = own > 0; }
  $("another").disabled = has.length >= MOST;
  const v = Math.log10(now.people); if (document.activeElement !== $("people")) $("people").value = v; $("people").style.setProperty("--v", `${v / 5 * 100}%`); $("o-people").textContent = whole(now.people); $("people").ariaValueText = whole(now.people);
  $("result").classList.toggle("short", !got); $("back").hidden = !now.own;
  $("crew").textContent = !has.length ? "No machine on this line" : !got ? `Your line: ${text}` : got.lines === 1 ? `One line of machines: ${text}` : `${whole(got.lines)} lines like this one: ${text} on each`;
  $("slow").textContent = got && !calm ? `Each light: one person's token, slowed ${whole(Math.max(1, LOOP / got.pass))} times` : "";
  $("hint").textContent = now.own ? compare(ai, has, network(ai, of(crew(chosen)), now.people)) : effort(ai);
  if (got) {
    $("each").replaceChildren(make("b", {textContent: `${said(got.each)} tokens per second`}), " for each person");
    $("network").replaceChildren(make("b", {textContent: plural(now.people, "person", "people")}), " answered at once by ", make("b", {textContent: plural(got.lines, "line")}), ", ", make("b", {textContent: plural(got.machines, "machine")}), ". ", make("b", {textContent: large(got.total * 86400 * KEPT)}), " tokens a day.");
  } else { $("each").replaceChildren("No answer"); $("network").textContent = "This line does not hold the AI: it cannot answer."; }
  versus(ai); people(); size(); if (calm) { shown = got?.total ?? 0; count(0); $("answer").textContent = got ? TEXT : ""; draw(0); stars(9000, 1); }
}
/** What each machine of the line does: how long it computes, how much of its memory it fills. */
function effort(ai) {
  const crowd = now.people / got.lines, busy = Math.min(100, Math.round(crowd / got.together * Math.max(...got.stages) / got.pass * 100)), used = Math.max(...got.layers) / ai.layers * (ai.experts + ai.rest + ai.state * crowd);
  return `Each machine computes up to ${busy}% of the time and fills ${whole(used)} of its ${KINDS[kinds[0]].gb} GB: ${busy < 75 ? "the line has room for more people" : "with more layers, it would answer fewer people"}.`;
}
/** The same machines without BLIN: each one alone, with the whole AI. */
function versus(ai) {
  $("versus").hidden = !got; if (!got) return;
  const all = apart(ai, of(kinds), got.lines, now.people), times = got.total / all, top = Math.max(all, got.total), bars = $("versus").querySelectorAll("div");
  [got.total, all].forEach((v, i) => { bars[i].style.setProperty("--w", v / top); bars[i].querySelector("b").textContent = said(round(v)); });
  $("times").replaceChildren(...times >= 1.05 ? [make("b", {textContent: `${times.toFixed(1)} times`}), " more, together"] : ["This AI is small enough", make("br"), "for one machine"]);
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
  const one = got && now.people / got.lines; $("crowd").classList.toggle("off", !got || !crowd);
  $("label").replaceChildren(...got ? [make("b", {textContent: got.lines === 1 ? "The line" : "One line"}), ` ${plural(kinds.length, "machine")}, ${plural(one, "person", "people")}`] : []);
}
function stars(t, dt) {
  if (!crowd) return; const a = sky.getBoundingClientRect(), b = $("crowd").getBoundingClientRect(), c = canvas.getBoundingClientRect(), x = b.width / 2, y = b.height * 0.47;
  const r = crowd.draw(t, dt, {x: b.x - a.x + x, y: b.y - a.y + y, half: Math.min(b.width * 0.5, b.height * 1.35), high: b.y - a.y - 34, low: b.y - a.y + b.height - 14}), size = Math.max(9, Math.min(r ?? 9, b.height * 0.42));
  $("ring").style.cssText = `left:${x}px;top:${y}px;width:${size * 2}px;height:${size * 2}px`; $("beam").style.cssText = `top:${y + size}px;height:${c.y - b.y - y - size}px`;
}

// ---- the line: each layer is a sheet of glass, each machine holds some of them, and each light is the token of a person, that goes through them all
const LOOP = 1700, DYE = [[255, 143, 84], [240, 120, 170], [160, 125, 250], [79, 189, 247]];  // ms that a token takes to cross the drawing; the colours along the line
const canvas = $("trip").querySelector("canvas"), g = canvas.getContext("2d"), sign = getComputedStyle(document.documentElement).getPropertyValue("--sign");
let boxes = [], sheets = [], still = null, bright = null, others = null, behind = [], tall = 0, lean = 0, rise = 0;
const dye = (k) => { const x = Math.min(0.999, k) * (DYE.length - 1), i = Math.floor(x); return DYE[i].map((v, c) => Math.round(v + (DYE[i + 1][c] - v) * (x - i))); };
/** How far from the cable a token may be at this place: spread out over the sheets of a machine, together between two of them. */
const spread = (x) => { const b = boxes.find((b) => x >= b.x && x <= b.x + b.w); return b ? 0.12 + 0.88 * Math.sin((x - b.x) / b.w * Math.PI) ** 0.5 : 0.12; };
function sheet(c, {x, w}) { c.beginPath(); c.moveTo(x, lean + 4); c.lineTo(x + w, 4); c.lineTo(x + w, tall - lean); c.lineTo(x, tall); c.closePath(); }
function layer(paint) { const e = make("canvas", {width: canvas.width, height: canvas.height}), c = e.getContext("2d"); c.scale(canvas.width / canvas.clientWidth, canvas.width / canvas.clientWidth); paint(c); return e; }
function size() {
  const w = canvas.clientWidth, h = canvas.clientHeight, dpr = Math.min(devicePixelRatio || 1, 2), n = kinds.length; canvas.width = w * dpr; canvas.height = h * dpr; boxes = []; sheets = []; behind = []; others = null; rise = (h - 26) * 0.4; tall = h - 26 - rise; lean = tall * 0.2; still = null; if (!w || !h || !n) return;
  const ai = AIS[now.ai], layers = got?.layers ?? kinds.map((k) => Math.max(1, Math.min(ai.layers, Math.floor(KINDS[k].lends / ((ai.experts + ai.rest) / ai.layers))))), sum = got ? ai.layers : Math.max(ai.layers, layers.reduce((s, x) => s + x, 0));
  const gap = n > 1 ? Math.min(34, w * 0.3 / (n - 1)) : 0, one = (w - gap * (n - 1)) / (sum + n * 0.6); let x = 0;
  layers.forEach((many, i) => { boxes.push({x, w: (many + 0.6) * one, layers: many}); for (let l = 0; l < many; l++) sheets.push({x: x + l * one, w: Math.max(2, one * 1.5), c: dye(x / w + l * one / w), first: l === 0}); x += (many + 0.6) * one + gap; });
  const glass = (c, top, low, edge) => { for (const s of sheets) { const f = c.createLinearGradient(0, 0, 0, tall), rgb = s.c.join(); f.addColorStop(0, `rgba(${rgb},${top})`); f.addColorStop(1, `rgba(${rgb},${low})`); c.fillStyle = f; sheet(c, s); c.fill(); c.strokeStyle = `rgba(${rgb},${edge})`; c.lineWidth = 1; c.stroke(); } };
  still = layer((c) => { c.fillStyle = "#3A5478"; boxes.forEach((b, i) => { const next = boxes[i + 1]; if (next) c.fillRect(b.x + b.w, tall / 2 - 1, next.x - b.x - b.w, 2); }); if (got) glass(c, 0.34, 0.06, 0.55); else glass(c, 0.1, 0.02, 0.2); c.font = `700 14px ${sign}`; c.fillStyle = "#A9B9CE"; c.textAlign = "center"; if (got && n < 30) for (const b of boxes) c.fillText(b.layers + (b.w > 74 ? " layers" : ""), b.x + b.w / 2, tall + 21); });
  bright = layer((c) => glass(c, 0.95, 0.5, 1));
  // every other line works at the same time: they stand behind, the furthest at the top. A few are drawn, one for each until there are ten
  for (let i = Math.min(got?.lines ?? 1, 10) - 1; i > 0; i--) { const s = 1 / (1 + 0.09 * i); behind.push({s, x: w * (1 - s) / 2, y: rise * (s - 0.55) / 0.45, dim: 0.62 * s ** 2.6}); }
  others = layer((c) => {
    for (const {s, x, y, dim} of [...behind, {s: 1, x: 0, y: rise, dim: 0}]) {  // a line hides those behind it
      c.save(); c.translate(x, y); c.scale(s, s); c.globalCompositeOperation = "destination-out"; for (const b of boxes) { sheet(c, {x: b.x, w: b.w}); c.fill(); }
      c.globalCompositeOperation = "source-over"; c.globalAlpha = dim; if (dim) { c.drawImage(bright, 0, 0, w, h); c.globalAlpha = dim * 1.6; c.lineWidth = 2; for (const b of sheets) { c.strokeStyle = `rgb(${b.c.join()})`; c.beginPath(); c.moveTo(b.x, lean + 4); c.lineTo(b.x + b.w, 4); c.stroke(); } } c.restore();
    }
  });
}
function draw(t) {
  const w = canvas.clientWidth, h = canvas.clientHeight, d = canvas.width / w; g.setTransform(d, 0, 0, d, 0, 0); g.globalCompositeOperation = "source-over"; g.clearRect(0, 0, w, h); if (!still) return;
  g.drawImage(others, 0, 0, w, h); g.setTransform(d, 0, 0, d, 0, rise * d); g.drawImage(still, 0, 0, w, h); if (!got || calm) return;
  const n = Math.min(110, Math.max(1, Math.round(now.people / got.lines))), mid = tall / 2, cross = (s) => s * (w + 60) - 20;  // one for each person of the line
  g.globalAlpha = Math.min(0.42, 0.1 + n * 0.012); g.drawImage(bright, 0, 0, w, h); g.globalAlpha = 1; g.globalCompositeOperation = "lighter"; g.lineCap = "round";
  for (let i = 0; i < n; i++) {
    const s = (t / LOOP + i / n + (i * 0.618 % 1) * 0.02) % 1, lane = ((i * 0.618034) % 1 - 0.5) * tall * 0.56, mine = i === 0, size = mine ? 5 : 2.6;
    for (let j = 0; j < 5; j++) { const x1 = cross(s) - j * 9, x0 = x1 - 9; g.globalAlpha = (1 - j / 5) ** 1.5 * (mine ? 1 : 0.75); g.strokeStyle = mine ? "#EDBE4F" : "#FFF3D6"; g.lineWidth = size * (1 - j * 0.16); g.beginPath(); g.moveTo(x0, mid + lane * spread(x0)); g.lineTo(x1, mid + lane * spread(x1)); g.stroke(); }
  }
  g.setTransform(d, 0, 0, d, 0, 0); g.fillStyle = "#FFF3D6";
  behind.forEach(({s, x, y}, i) => { for (let j = 0; j < 7; j++) { const k = (t / LOOP + j / 7 + i * 0.618) % 1; g.globalAlpha = s * Math.min(1, k * 8, (1 - k) * 8); g.fillRect(x + k * w * s, y + 5 * s, 9 * s, 2 * s); } });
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
