// The page /simulation: an AI, a crowd, and what the same machines write for it, each alone and then together. speed.js calculates; no AI runs.
import {AIS, KINDS, PLACES, apart, cut, line, network, piece, router} from "./speed.js";
import {city} from "./city.js";

const $ = (id) => document.getElementById(id), calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const make = (tag, set = {}, ...inside) => { const e = Object.assign(document.createElement(tag), set); e.append(...inside); return e; };
const MOST = 40;  // machines that the visitor may put on a line
const said = (n) => n >= 10 ? whole(n) : n.toFixed(1), whole = (n) => Math.round(n).toLocaleString("en-US");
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
let got = null, all = 0, kinds = [], chosen = {}, was = "";
function show() {
  const ai = AIS[now.ai], best = router(ai, now.people); chosen = {[best.kind]: best.n};
  const has = crew(now.own ?? chosen), text = names(has); if (text === names(crew(chosen))) now.own = null;
  kinds = holds(has) ?? has; got = kinds.length ? network(ai, of(kinds), now.people) : null; all = got ? apart(ai, of(kinds), got.lines, now.people) : 0;
  history.replaceState(null, "", "#" + [now.ai, ...now.own ? Object.entries(now.own).filter(([, n]) => n).map(([k, n]) => `${k}x${n}`) : [], now.people].join());
  for (const i of document.querySelectorAll("#ais input")) i.checked = i.value === now.ai;
  for (const {k, n, more, row} of rows) { const own = has.filter((x) => x === k).length; n.textContent = own; more.disabled = has.length >= MOST; row.hidden = !own; $("another").querySelector(`[value=${k}]`).hidden = own > 0; }
  $("another").disabled = has.length >= MOST;
  const v = Math.log10(now.people); if (document.activeElement !== $("people")) $("people").value = v; $("people").style.setProperty("--v", `${v / 5 * 100}%`); $("o-people").textContent = whole(now.people); $("people").ariaValueText = whole(now.people);
  $("result").classList.toggle("short", !got); $("back").hidden = !now.own; $("why").hidden = !got; $("hint").textContent = now.own ? compare(ai, has, network(ai, of(crew(chosen)), now.people)) : "";
  const times = got ? got.total / all : 1; $("times").replaceChildren(...times >= 1.05 ? [make("b", {textContent: `${times.toFixed(1)} times`}), " more"] : ["Small enough for one machine"]);
  $("network").replaceChildren(...!got ? ["This line does not hold the AI: it cannot answer."] : [make("b", {textContent: plural(now.people, "person", "people")}), ", ", make("b", {textContent: plural(got.lines, "line")}), ` of ${plural(kinds.length, "machine")}, `, make("b", {textContent: `${said(got.each)} tokens per second`}), " for each person.", make("span", {textContent: "A window is a person, a tower is a line."})]);
  $("stays").textContent = got ? `, ${outside(ai)}% in slow memory` : "";
  const top = Math.max(all, got?.total ?? 0), key = now.ai + text; crowd?.set(got ? now.people : 0, got ? now.people / got.lines : 1, got ? [all / top * 0.96, got.total / top * 0.96] : [0, 0], key !== was); was = key;
  size(); if (calm) { shown = [all, got?.total ?? 0]; count(0); tick(9000); }
}
/** How much of the AI a machine alone leaves in the ordinary memory of its computer, in %. */
const outside = (ai) => { const own = of(kinds).reduce((s, m) => s + m.lends, 0) / kinds.length; return Math.max(0, Math.round((1 - own / (ai.experts + ai.rest)) * 100)); };
/** What the visitor's line changes, next to the router's. */
function compare(ai, has, router) {
  const small = [...new Set(has.filter((k) => !able(k)))].map((k) => KINDS[k].name).join(" and ");
  if (!got) { const missing = ai.experts + ai.rest - of(has.filter(able)).reduce((s, m) => s + m.lends, 0); return missing > 0 ? `${whole(Math.max(1, missing))} GB are missing to hold it.` : "Its layers cannot be shared out between these machines."; }
  if (small && kinds.length < has.length) return `${small}: too small for a piece of this AI.`;
  const faster = got.each > router.each * 1.02, slower = got.each < router.each * 0.98;
  return `${faster ? "Faster" : slower ? "Slower" : "As fast"} for each person (${said(got.each)} instead of ${said(router.each)}), ${got.most === router.most ? "the same room" : `room for ${got.most} people on a line instead of ${router.most}`}.`;
}

// ---- why: the page of the question mark, with the figures of the AI and of the line that are on the screen
$("why").onclick = () => {
  const ai = AIS[now.ai], m = KINDS[kinds[0]], weight = whole(ai.experts + ai.rest), one = got.total / all, fits = outside(ai) === 0, slower = Math.round(m.gbs / 100);
  $("more-title").textContent = one >= 1.05 ? `Why ${one.toFixed(1)} times more?` : "Why no more here?";
  $("fit-title").textContent = fits ? "Alone, the AI fits" : one >= 1.05 ? "Alone, the AI does not fit" : "Alone, the AI almost fits"; $("gap-title").textContent = one >= 1.05 ? "A crowd makes the gap wider" : "Even with a crowd";
  $("fit").textContent = fits ? `${ai.name} weighs ${weight} GB: one ${m.name} holds it whole, and needs nobody.` : `${ai.name} weighs ${weight} GB. One ${m.name} lends ${whole(m.lends)}. The other ${outside(ai)}% waits in the ordinary memory of the computer, ${slower} times slower, and every token goes through it.`;
  $("share").textContent = `${plural(kinds.length, "machine")} hold all of it in fast memory. They work at the same time, each on the words of other people, like an assembly line.${one >= 1.05 ? "" : " But a word has to visit them all, and here that costs more than it brings: BLIN is made for the AIs that no machine holds."}`;
  const most = got.most, some = [1, ...[4, 16, 64].filter((n) => n < most * 0.7), most].filter((n, i, a) => a.indexOf(n) === i).map((n) => [n, line(ai, of(kinds), PLACES.city, n).all / apart(ai, of(kinds), 1, n)]), top = Math.max(1, ...some.map(([, x]) => x));
  $("gap").replaceChildren(...some.map(([n, x]) => { const row = make("li", {}, make("span", {textContent: plural(n, "person", "people")}), make("i"), make("b", {textContent: `× ${x.toFixed(1)}`})); row.style.setProperty("--w", x / top); return row; }));
  $("crowded").textContent = `On one line, against the same ${plural(kinds.length, "machine")} each alone.`;
  $("more").showModal();
};
$("more").onclick = (e) => { if (e.target === $("more")) $("more").close(); };  // outside of it

// ---- everyone's tokens in a second
let shown = [0, 0]; const totals = [$("alone"), $("ours")].map((e) => e.querySelector("b"));
function count(dt) { [all, got?.total ?? 0].forEach((to, i) => { shown[i] += (to - shown[i]) * Math.min(1, dt * 6); if (Math.abs(to - shown[i]) < Math.max(0.05, to * 0.002)) shown[i] = to; const text = shown[i] ? said(round(shown[i])) : "0"; if (totals[i].textContent !== text) totals[i].textContent = text; }); }

// ---- one line of machines, together and then each alone. Each sheet of glass is a layer, each light is a token: as many cross in a second as the calculation says
const sky = $("city").querySelector("canvas"), crowd = city(sky, calm);
const CROSS = 1.15, DYE = [[255, 143, 84], [240, 120, 170], [160, 125, 250], [79, 189, 247]], GREY = [92, 112, 142];  // seconds that a light takes to cross the drawing; the colours along the line
const strips = [$("line"), $("lone")].map((canvas, alone) => ({canvas, alone: !!alone, g: canvas.getContext("2d"), still: null, lights: []}));
const dye = (k) => { const x = Math.min(0.999, k) * (DYE.length - 1), i = Math.floor(x); return DYE[i].map((v, c) => Math.round(v + (DYE[i + 1][c] - v) * (x - i))); };
const spark = make("canvas", {width: 32, height: 32}); { const c = spark.getContext("2d"), f = c.createRadialGradient(16, 16, 0, 16, 16, 16); f.addColorStop(0, "#fff"); f.addColorStop(0.28, "#FFF6E0"); f.addColorStop(0.42, "#F8D68355"); f.addColorStop(1, "#EDBE4F00"); c.fillStyle = f; c.fillRect(0, 0, 32, 32); }
const chance = (n) => { const x = Math.sin(n * 12.9898) * 43758.5453; return x - Math.floor(x); };
function size() {
  const ai = AIS[now.ai], n = kinds.length, layers = got?.layers ?? kinds.map(() => 1), sum = layers.reduce((s, x) => s + x, 0);
  for (const s of strips) {
    const {canvas} = s, w = canvas.clientWidth, h = canvas.clientHeight, dpr = Math.min(devicePixelRatio || 1, 2); canvas.width = w * dpr; canvas.height = h * dpr; s.still = null; s.lights = []; if (!w || !h || !n) continue;
    const gap = n > 1 ? Math.min(26, w * 0.25 / (n - 1)) : 0, one = (w - gap * (n - 1)) / (sum + n * 0.6), lean = h * 0.16; let x = 0;
    const boxes = layers.map((many) => { const b = {x, w: (many + 0.6) * one, many}; x += b.w + gap; return b; });
    s.still = make("canvas", {width: canvas.width, height: canvas.height}); const c = s.still.getContext("2d"); c.scale(dpr, dpr);
    boxes.forEach((b, i) => {
      const own = KINDS[kinds[i]].lends / (ai.experts + ai.rest), many = s.alone ? ai.layers : b.many, each = b.w / (many + 0.6); b.fast = s.alone ? Math.min(1, own) : 1;
      for (let l = 0; l < many; l++) {
        const at = b.x + l * each, wide = Math.max(1.5, each * 1.5), rgb = (s.alone && l >= many * own ? GREY : dye((b.x + (s.alone ? b.w / 2 : l * each)) / w)).join(), on = got ? s.alone && l >= many * own ? 0.55 : 1 : 0.3, f = c.createLinearGradient(0, 0, 0, h);
        f.addColorStop(0, `rgba(${rgb},${0.42 * on / (s.alone ? 1.6 : 1)})`); f.addColorStop(1, `rgba(${rgb},${0.1 * on})`); c.fillStyle = f; c.beginPath(); c.moveTo(at, lean); c.lineTo(at + wide, 1); c.lineTo(at + wide, h - lean); c.lineTo(at, h - 1); c.closePath(); c.fill(); if (each > 3) { c.strokeStyle = `rgba(${rgb},${0.6 * on})`; c.lineWidth = 1; c.stroke(); }
      }
    });
    if (!got) continue;
    const speed = w / CROSS, lanes = (i) => lean + 6 + chance(i) * (h - 2 * lean - 12);
    if (!s.alone) { const many = Math.min(1500, Math.max(1, Math.round(got.all * CROSS))); for (let i = 0; i < many; i++) s.lights.push({y: lanes(i), from: -8, to: w + 8, at: (i + 0.7 * chance(i + 0.5)) / many, s: CROSS}); }
    else for (const b of boxes) {  // slow where the layers are in the ordinary memory
      const s1 = b.w * b.fast / speed, s2 = b.w * (1 - b.fast) / speed * 7, many = all / got.machines * (s1 + s2), whole = Math.floor(many) + (chance(b.x) < many % 1); for (let i = 0; i < whole; i++) s.lights.push({y: lanes(i + b.x), from: b.x, to: b.x + b.w, at: (i + 0.7 * chance(i + b.x)) / whole, s: s1 + s2, turn: s1 / (s1 + s2), fast: b.fast});
    }
  }
}
function draw(t) {
  for (const {canvas, g, still, lights} of strips) {
    if (!still) { g.clearRect(0, 0, canvas.width, canvas.height); continue; }
    const d = canvas.width / canvas.clientWidth, r = 4.6; g.setTransform(1, 0, 0, 1, 0, 0); g.globalCompositeOperation = "source-over"; g.clearRect(0, 0, canvas.width, canvas.height); g.drawImage(still, 0, 0); g.setTransform(d, 0, 0, d, 0, 0); g.globalCompositeOperation = "lighter";
    for (const l of lights) { let k = (t / 1000 / l.s + l.at) % 1; if (l.turn !== undefined) k = k < l.turn ? k / l.turn * l.fast : l.fast + (k - l.turn) / (1 - l.turn) * (1 - l.fast); g.drawImage(spark, l.from + k * (l.to - l.from) - r, l.y - r, r * 2, r * 2); }
  }
}

let last = 0;
function tick(t) {
  const dt = Math.min(0.25, (t - last) / 1000), box = sky.getBoundingClientRect(), ours = $("ours").getBoundingClientRect(); last = t;
  if (!calm) count(dt); if (!$("more").open || calm) { crowd?.draw(t, calm ? 1 : dt, ours.x - box.x, box.height * 0.36); draw(t); } if (!calm) requestAnimationFrame(tick);
}
new ResizeObserver(() => { size(); if (calm) tick(9000); }).observe($("result"));
show(); ais.scrollLeft = document.querySelector("#ais :checked").parentNode.offsetLeft - 20;  // on a phone, the AIs are a row that scrolls
if (!calm) requestAnimationFrame(tick);
