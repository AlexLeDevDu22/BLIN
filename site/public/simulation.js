// The page /simulation: a model, a crowd, a line of machines, and what they give the traditional way and with BLIN. speed.js calculates; no AI runs.
import {AIS, KINDS, PLACES, apart, cut, line, lonely, network, piece, router, time} from "./speed.js";
import {city} from "./city.js";
import {dot, layers} from "./layers.js";
import {follow} from "./chain.js";

const $ = (id) => document.getElementById(id), find = (css) => document.querySelector(css), calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const make = (tag, set = {}, ...inside) => { const e = Object.assign(document.createElement(tag), set); e.append(...inside); return e; };
const MOST = 40, CROWD = 1e5;  // machines that the visitor may put on a line, and people
const said = (n) => n >= 10 ? whole(n) : n.toFixed(1), whole = (n) => Math.round(n).toLocaleString("en-US");
const round = (n) => n >= 1000 ? +n.toPrecision(3) : n;  // no more figures than a calculation deserves
const plural = (n, one, many = `${one}s`) => `${whole(n)} ${n === 1 ? one : many}`, percent = (x) => x > 0 && x < 0.01 ? "under 1%" : `${Math.round(x * 100)}%`;
const size = (n) => n >= 1e12 ? `${+(n / 1e12).toPrecision(3)} trillion` : `${Math.round(n / 1e9)} billion`, weighs = (ai) => ai.experts + ai.rest;

// ---- the choices, which the address of the page keeps: #deepseek,10000 for the router's line, #deepseek,b200x8,10000 for the visitor's
const now = {ai: "deepseek", people: 10000, own: null};
function recall() {
  const [ai, ...rest] = location.hash.slice(1).split(","); if (!AIS[ai]) return false;
  now.ai = ai; now.own = null;
  for (const x of rest) { const [k, n] = x.split("x"); if (KINDS[k] && +n >= 1) (now.own ??= {})[k] = Math.min(MOST, Math.round(+n)); }
  const people = rest.map(Number).find((n) => n >= 1); if (people) now.people = Math.min(CROWD, Math.round(people)); return true;
}
recall();
const crew = (own) => Object.keys(KINDS).flatMap((k) => Array(own[k] ?? 0).fill(k)).slice(0, MOST), of = (kinds) => kinds.map((k) => KINDS[k]);
const able = (k) => KINDS[k].lends >= piece(AIS[now.ai]);
const holds = (kinds) => [kinds, kinds.filter(able)].find((some) => some.length && cut(AIS[now.ai], of(some), 1));  // all of them, or those that are not too small
const names = (kinds) => Object.keys(KINDS).filter((k) => kinds.includes(k)).map((k) => `${kinds.filter((x) => x === k).length} ${KINDS[k].name}`).join(" + ");

// ---- the model
const kindOf = (ai) => ai.chosen[0] ? "Mixture of experts" : "Dense";
for (const [k, ai] of Object.entries(AIS).sort(([, a], [, b]) => b.params - a.params)) {
  const input = make("input", {type: "radio", name: "ai", value: k, onchange: () => { now.ai = k; now.own = null; show(); }});
  $("ais").append(make("label", {onclick: (e) => { if (e.detail) open(false); }}, input, make("b", {textContent: ai.name}, ...ai.fresh ? [make("em", {textContent: "new", title: `${ai.by}, ${ai.fresh}`})] : []), make("span", {textContent: ai.by}), make("span", {textContent: kindOf(ai)}), make("span", {className: "num", textContent: size(ai.params)})));
}
function open(yes, back = true) {
  if ($("ais").hidden === !yes) return;
  $("ais").hidden = !yes; $("picked").ariaExpanded = String(yes); if (yes) find("#ais :checked").focus(); else if (back) $("picked").focus({preventScroll: true});
}
$("picked").onclick = () => open($("ais").hidden);
addEventListener("pointerdown", (e) => { if (!$("pick").contains(e.target)) open(false, false); });
$("pick").onkeydown = (e) => { if (e.key === "Escape" || e.key === "Enter" && e.target.name === "ai") { e.preventDefault(); open(false); } };
$("pick").addEventListener("focusout", (e) => { if (e.relatedTarget && !$("pick").contains(e.relatedTarget)) open(false, false); });

// ---- the crowd
$("crowd").oninput = (e) => { const n = 10 ** +e.target.value; now.people = +n.toPrecision(n < 100 ? 1 + (n >= 10) : 2); show(); };
$("count").onchange = (e) => { const n = parseInt(e.target.value.replace(/\D/g, ""), 10); if (n) now.people = Math.min(CROWD, n); e.target.value = whole(now.people); show(); };
$("count").oninput = () => wide();
const ruler = make("canvas").getContext("2d");
function wide() {  // the field is a word of the sentence
  const e = $("count"), css = getComputedStyle(e), px = parseFloat(css.fontSize); ruler.font = `600 ${px}px ${css.fontFamily}`;
  e.style.width = `${Math.max(0.6 * px, ruler.measureText(e.value).width + e.value.length * (parseFloat(css.letterSpacing) || 0) + 0.06 * px)}px`;
}
document.fonts.ready.then(wide);
for (let i = 0; i <= 5; i++) { const n = 10 ** i, b = make("button", {type: "button", value: n, textContent: n < 1000 ? n : `${n / 1000}k`, ariaLabel: plural(n, "person", "people"), onclick: () => { now.people = n; show(); }}); b.style.setProperty("--at", i / 5); $("ticks").append(b); }
/** The crowd that the visitor drags over: each figure is a place on the scale, not a person; the further right, the denser. Those who ask are lit. */
const GRIP = 44;  // pixels of the handle, as in simulation.css
let glow = calm ? 1 : -0.05;  // how far the light has come: it walks to the chosen place
function mass() {
  const canvas = find("#mass canvas"), g = canvas.getContext("2d"), W = canvas.clientWidth, h = canvas.clientHeight, w = $("mass").clientWidth, base = $("mass").clientHeight, dpr = Math.min(devicePixelRatio || 1, 2), lit = Math.log10(now.people) / 5; if (!w) return;
  if (calm) glow = lit;
  canvas.width = W * dpr; canvas.height = h * dpr; g.scale(dpr, dpr);
  const at = (x) => Math.max(0, (x - GRIP / 2) / (w - GRIP)), big = Math.min(104, base * 0.62), small = Math.max(15, base * 0.15);
  const tall = (x) => small + (big - small) * (1 - Math.min(1, at(x))) ** 3.2, hill = (x) => big + (h - big - 4) * Math.min(1, Math.max(0, x - GRIP / 2) / (W - GRIP / 2)) ** 3;  // under the words, then up to the window's edge
  const last = Math.ceil(h / (small * 0.6));
  for (let r = last; r >= 0; r--) {  // the back rows first
    const on = new Path2D(), off = new Path2D();
    for (let x = GRIP / 2 + (r % 2) * tall(GRIP / 2) * 0.24; x < W + small; x += tall(x) * 0.54) {
      const odd = Math.sin(x * 12.9898 + r * 78.233) * 43758.5453 % 1, t = tall(x) * (1 + 0.09 * odd), up = r * tall(x) * 0.6; if (r && up + t > hill(x)) continue;  // no two of the same height
      const foot = h - up, body = at(x) <= glow + 1e-6 ? on : off;
      body.moveTo(x + t * 0.13, foot - t * 0.8); body.arc(x, foot - t * 0.8, t * 0.13, 0, 7);
      body.roundRect(x - t * 0.19, foot - t * 0.62, t * 0.38, t * 0.62, [t * 0.18, t * 0.18, 0, 0]);
    }
    const far = 0.55 * (r / last) ** 0.7, mix = (a, b) => `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * far))})`;
    g.fillStyle = mix([42, 53, 72], [12, 17, 27]); g.fill(off); g.fillStyle = mix([240, 220, 78], [70, 64, 34]); g.fill(on);
    g.lineWidth = 1; g.strokeStyle = "#070A11"; g.stroke(off); g.stroke(on);
  }
  const x = GRIP / 2 + lit * (w - GRIP); g.fillStyle = "#F4F3EC"; g.fillRect(x - 1, h - Math.min(h, hill(x) + 14), 2, h);
}
$("count").onfocus = (e) => e.target.select();
$("controls").onsubmit = (e) => { e.preventDefault(); $("count").blur(); };

// ---- the hardware
const change = (k, d) => { now.own ??= {...chosen}; now.own[k] = Math.max(0, (now.own[k] ?? 0) + d); show(); };
const rows = Object.entries(KINDS).map(([k, m]) => {
  const n = make("output"), step = (d, text) => make("button", {type: "button", textContent: text, ariaLabel: `${d > 0 ? "Add" : "Remove"} one ${m.name}`, onclick: () => change(k, d)});
  const more = step(1, "+"), row = make("div", {className: "kind"}, make("span", {}, m.name, make("small", {textContent: `${m.gb} GB, ${whole(m.gbs)} GB/s`})), step(-1, "−"), n, more);
  $("rack").append(row); $("another").append(make("option", {value: k, textContent: `${m.name}, ${m.gb} GB`})); return {k, n, more, row};
});
$("another").onchange = (e) => { const k = e.target.value; e.target.value = ""; if (k) change(k, 1); };
$("back").onclick = () => { now.own = null; show(); };
addEventListener("hashchange", () => { if (recall()) show(); });

// ---- what the router makes of them, and what the visitor changes
const shown = {all: [0, 0]}, towers = city(find("#city canvas"), calm);
let kept = 0, got = null, all = 0, kinds = [], chosen = {}, was = "", drawn = "", since = performance.now(), spent = null;
function show() {
  const ai = AIS[now.ai], best = router(ai, now.people); chosen = {[best.kind]: best.n};
  const has = crew(now.own ?? chosen), text = names(has); if (text === names(crew(chosen))) now.own = null;
  kinds = holds(has) ?? has; got = kinds.length ? network(ai, of(kinds), now.people) : null; all = got ? apart(ai, of(kinds), got.lines, now.people) : 0; spent = got && time(ai, of(kinds), got, now.people);
  const state = "#" + [now.ai, ...now.own ? Object.entries(now.own).filter(([, n]) => n).map(([k, n]) => `${k}x${n}`) : [], now.people].join(); clearTimeout(kept); kept = setTimeout(() => history.replaceState(null, "", state), 250);  // browsers refuse a hundred changes in a drag
  for (const i of document.querySelectorAll("#ais input")) i.checked = i.value === now.ai;
  $("picked").querySelector("b").textContent = ai.name; $("weight").textContent = `${ai.name} has ${size(ai.params)} parameters and weighs ${whole(weighs(ai))} GB.`; $("who").textContent = now.people === 1 ? "person asks" : "people ask";
  for (const {k, n, more, row} of rows) { const own = has.filter((x) => x === k).length; n.textContent = own; more.disabled = has.length >= MOST; row.hidden = !own; $("another").querySelector(`[value=${k}]`).hidden = own > 0; }
  $("another").disabled = has.length >= MOST; $("back").hidden = !now.own;
  $("hint").textContent = now.own ? compare(ai, has, network(ai, of(crew(chosen)), now.people)) : "Chosen by the router for this crowd.";
  const v = Math.log10(now.people); if (document.activeElement !== $("crowd")) $("crowd").value = v; $("crowd").ariaValueText = whole(now.people);
  if (document.activeElement !== $("count")) $("count").value = whole(now.people);
  wide(); mass(); for (const b of $("ticks").children) b.ariaPressed = String(+b.value === now.people);
  document.body.classList.toggle("short", !got); for (const id of ["why", "gap"]) $(id).hidden = !got; $("scale").hidden = !got || !towers;
  const times = got ? got.total / all : 1;
  $("network").replaceChildren(...!got ? ["This line does not hold the model: it cannot answer."] : times >= 1.05 ? [`Same ${plural(got.machines, "machine")}. `, make("b", {textContent: `${times.toFixed(1)}×`}), " more tokens."] : ["This model is small enough: a line of machines brings nothing here."]);
  if (state !== was) since = performance.now();
  facts(ai); if (got) { why(ai, times); gap(ai); }
  const top = Math.max(all, got?.total ?? 0), key = now.ai + text; towers?.set(got ? now.people : 0, got ? now.people / got.lines : 1, got ? [all / top * 0.96, got.total / top * 0.96] : [0, 0], key !== drawn, got ? [all, got.total] : [0, 0]); drawn = key; was = state;
  if (got) $("scale").textContent = `A tower is a line of ${plural(kinds.length, "machine")}, a window is a person: it lights up when this person gets tokens.${calm ? "" : ` Each rising light is ${plural(towers?.dot, "token")} computed.`}`;
  plan(ai); if (calm) { shown.all = [all, got?.total ?? 0]; count(0); tick(9000); }
}
/** What the visitor's line changes, next to the router's. */
function compare(ai, has, router) {
  const small = [...new Set(has.filter((k) => !able(k)))].map((k) => KINDS[k].name).join(" and ");
  if (!got) { const missing = weighs(ai) - of(has.filter(able)).reduce((s, m) => s + m.lends, 0); return missing > 0 ? `${whole(Math.max(1, missing))} GB are missing to hold it.` : "Its layers cannot be shared out between these machines."; }
  if (small && kinds.length < has.length) return `${small}: too small for a piece of this model.`;
  const differs = said(got.each) !== said(router.each), faster = got.each > router.each;
  return `${differs ? `${faster ? "Faster" : "Slower"} for each person (${said(got.each)} tokens/s instead of ${said(router.each)})` : "As fast for each person"}, ${got.most === router.most ? "the same room" : `room for ${got.most} people on a line instead of ${router.most}`}.`;
}

// ---- the figures under the two cities
const TIPS = {
  people: "Everyone who asks at the same moment. On both sides, all of them get an answer.",
  machine: "The total, shared out between the machines. It says how well each one is used.",
  machines: "The same hardware on both sides, so that the comparison is fair.",
  copies: "How many times the whole model sits in the memory of these machines.",
  useful: "The part of its time that a machine spends computing, on average. The rest is lost: it waits for a memory that is too slow, or has nothing to do.",
};
const fact = (name, value, unit, tip) => make("div", {}, make("dt", {}, name, make("button", {type: "button", className: "tip", textContent: "?", ariaLabel: `${name}: ${TIPS[tip]}`})), make("dd", {textContent: value}, ...unit ? [make("small", {textContent: ` ${unit}`})] : []));
function facts() {
  for (const [id, total, copies, use] of [["facts-alone", all, got?.machines, spent?.alone], ["facts-ours", got?.total, got?.lines, spent?.ours]]) {
    const list = got ? [fact("People answered at once", whole(now.people), "", "people"), fact("Per machine", said(total / got.machines), "tokens/s", "machine"), fact("Machines", whole(got.machines), "", "machines"), fact("Copies of the model", whole(copies), "", "copies"), fact("Time spent on useful work", percent(use.works), "", "useful")] : [];
    if (got) { list[4].className = "use"; list[4].append(bar(use)); } $(id).replaceChildren(...list); for (const b of $(id).querySelectorAll(".tip")) b.dataset.tip = b.ariaLabel.split(": ").slice(1).join(": ");
  }
}
/** A stretch of time: work, wait, nothing. */
const bar = (use, words = false) => make("div", {className: "bar"}, ...["works", "waits", "idle"].filter((k) => use[k] > 0.004).map((k) => {
  const i = make("i", {className: k}); i.style.flexGrow = use[k]; if (words && use[k] > 0.13) i.textContent = `${percent(use[k])} ${{works: "useful work", waits: "waiting for slow memory", idle: "nothing to do"}[k]}`; return i;
}));

// ---- where the speed goes: the model of the two ways, and what a machine does with its time
const strips = {lone: layers(find("#lone-way canvas"), calm), line: layers(find("#line-way canvas"), calm)};
const outside = (ai) => { const own = of(kinds).reduce((s, m) => s + m.lends, 0) / kinds.length; return Math.max(0, 1 - own / weighs(ai)); };  // what a machine alone leaves in the ordinary memory of its computer
function why(ai, times) {
  const m = KINDS[kinds[0]], far = outside(ai), one = lonely(ai, m, Math.max(1, now.people / got.machines)), lost = 1 - spent.alone.works, slower = Math.max(1, Math.round(m.gbs / 100)), gain = times >= 1.05, GB = whole(weighs(ai));
  const n = kinds.length, most = Math.max(...got.layers), least = Math.min(...got.layers), few = most === least ? plural(most, "layer") : `${least} to ${most} layers`;
  find("#why h2").textContent = gain ? `The traditional way, ${percent(lost)} of the machine time is lost` : "Here, a machine alone does well";
  find("#why .lead").textContent = gain ? "A graphics card is fast because its own memory is fast. When the model does not fit in it, the card spends its time waiting. The hardware is the same on both sides: only the waiting changes." : far ? "This model almost fits in one card, so little time is lost. BLIN is made for the models that no machine holds." : "This model fits in one card, so nothing waits for a slow memory. BLIN is made for the models that no machine holds.";
  find("#lone-way .what").textContent = `One machine out of ${whole(got.machines)}: it holds all ${ai.layers} layers`; find("#line-way .what").textContent = `One line out of ${whole(got.lines)}: ${plural(n, "machine")}, ${few} each`;
  for (const [id, total] of [["#lone-way dl", all], ["#line-way dl", got.total]]) find(id).replaceChildren(...[["per person", total / now.people], ["per machine", total / got.machines]].map(([what, v]) => make("div", {}, make("dt", {textContent: what}), make("dd", {textContent: said(v)}, make("small", {textContent: " tokens/s"})))));
  find("#lone-way .clock").replaceChildren(bar(spent.alone, true)); find("#line-way .clock").replaceChildren(bar(spent.ours, true));
  const li = (title, text) => make("li", {}, make("b", {textContent: title}), text), ms = (v) => v >= 10 ? whole(v) : v.toFixed(1);
  $("lost-title").textContent = gain ? "How the traditional way wastes a card" : "What a machine alone does";
  $("lost").replaceChildren(...far ? [
    li("The model is too large.", `It weighs ${GB} GB. One ${m.name} lends ${whole(m.lends)}.`),
    li(`${percent(far)} goes to the ordinary memory.`, `That is the memory of the computer around the card, ${slower} times slower.`),
    li("The card waits for it, at every pass.", `Out of ${ms(one.pass)} ms, it works for ${ms(one.pass - one.waits)} and waits for ${ms(one.waits)}.`),
    li("Every machine repeats it.", `${whole(got.machines)} machines load the same ${GB} GB, and all of them wait.`)] : [li("The model fits.", `It weighs ${GB} GB, and one ${m.name} lends ${whole(m.lends)}.`), li("Nothing crosses a network.", "Each machine answers its own people at full speed.")]);
  $("kept-title").textContent = "What BLIN does instead";
  $("kept").replaceChildren(
    li("The model is cut between its layers.", `Each machine takes ${few} out of ${ai.layers}.`),
    li("What it takes fits in its fast memory.", `No card waits for a slow one.`),
    li("Nobody waits for a turn.", got.lines * n > 1 && spent.ours.works > 0.5 ? `While your token is on the next machine, this one computes for somebody else: ${percent(spent.ours.works)} of its time is useful.` : `With a crowd, each machine computes for somebody else while your token is further on. With so few people, the machines are free most of the time: ${percent(spent.ours.works)} of it is useful.`),
    li("The price is the trip.", `A token crosses ${plural(n, "machine")}, about ${PLACES.city.ms.toFixed(0)} ms apart.${gain ? "" : " Here it costs more than it brings."}`));
}
function plan(ai) {
  if (!got) return;
  const far = outside(ai), quick = Math.max(0, Math.min(ai.layers, ai.layers * (1 - far))), m = KINDS[kinds[0]], n = kinds.length, wide = find("#line-way canvas").clientWidth, gap = n > 1 ? Math.min(12, wide * 0.18 / (n - 1)) : 0;
  const each = dot(got.all, wide);  // the same on both drawings
  strips.lone.set([{many: quick, fast: true}, {many: ai.layers - quick, fast: false}].filter((p) => p.many > 0.01), 0, all / got.machines, each); strips.line.set(got.layers.map((many) => ({many, fast: true})), gap, got.all, each);
  const span = (grow, text, title = text) => { const s = make("span", {textContent: text, title}); s.style.flexGrow = grow; return s; };
  find("#lone-way .spans").replaceChildren(...far ? [span(1 - far, 1 - far > 0.3 || wide > 700 && 1 - far > 0.12 ? "fast memory" : "fast", `The ${whole(m.lends)} GB that the card lends`), span(far, wide > 520 ? `ordinary memory, ${Math.max(1, Math.round(m.gbs / 100))} times slower` : "slow memory")] : [span(1, "fast memory")]);
  const room = wide / n; find("#line-way .spans").style.gap = `${gap}px`; find("#line-way .spans").replaceChildren(...got.layers.map((many, i) => span(many, room > 100 ? `machine ${i + 1}` : room > 22 ? `${i + 1}` : "", `Machine ${i + 1}, ${KINDS[kinds[i]].name}: ${plural(many, "layer")}`)));
  $("dots").textContent = `Each bar is a layer, each dot ${each > 1 ? `${each} tokens` : "a token"}: as many cross in a second as calculated.`;
}

// ---- more people, a wider gap
function gap(ai) {
  const most = got.most, some = [1, ...[4, 16, 64].filter((n) => n < most * 0.7), most].filter((n, i, a) => a.indexOf(n) === i).map((n) => [n, apart(ai, of(kinds), 1, n), line(ai, of(kinds), PLACES.city, n).all]), last = some.at(-1), gains = last[2] / last[1] >= 1.05;
  find("#gap h2").textContent = gains && last[2] / last[1] > some[0][2] / some[0][1] ? "The more people ask, the wider the gap" : "What a crowd changes";
  find("#gap .lead").textContent = `One line of ${plural(kinds.length, "machine")}, against the same machines each on its own. In tokens per second, for everyone.`;
  find("#gap tbody").replaceChildren(...some.map(([n, own, ours]) => { const row = make("tr", {}, make("th", {scope: "row", textContent: whole(n)}), ...[own, ours].map((v, i) => { const s = make("span", {textContent: said(v)}), td = make("td", {className: i ? "with" : ""}, s); td.style.setProperty("--w", v / Math.max(...some.flat().filter((_, j) => j % 3))); return td; }), make("td", {}, make("b", {textContent: `${(ours / own).toFixed(1)}×`}))); return row; }));
}

// ---- everyone's tokens in a second, and since the visitor chose
const totals = [find("#alone .total b"), find("#ours .total b")], each = [find("#alone .each b"), find("#ours .each b")], made = [find("#made-alone b"), find("#made-ours b")];
function count(dt, t = since) {
  [all, got?.total ?? 0].forEach((to, i) => {
    shown.all[i] += (to - shown.all[i]) * Math.min(1, dt * 7); if (Math.abs(to - shown.all[i]) < Math.max(0.05, to * 0.002)) shown.all[i] = to;
    const text = shown.all[i] ? said(round(shown.all[i])) : "0", sum = whole(to * Math.max(0, t - since) / 1000), one = shown.all[i] ? said(shown.all[i] / now.people) : "0"; if (totals[i].textContent !== text) totals[i].textContent = text; if (each[i].textContent !== one) each[i].textContent = one; if (made[i].textContent !== sum) made[i].textContent = sum;
  });
}

const sky = find("#city canvas"), seen = (e) => { const b = e.getBoundingClientRect(); return b.bottom > 0 && b.top < innerHeight; };
let last = 0;
function tick(t) {
  const dt = Math.min(0.25, (t - last) / 1000); last = t; if (!calm) count(dt, t);
  const goal = Math.log10(now.people) / 5; if (!calm && glow !== goal) { glow = Math.abs(goal - glow) < 0.002 ? goal : glow + (goal - glow) * (1 - Math.exp(-dt * 7)); mass(); }
  if (seen(sky)) towers?.draw(t, calm ? 1 : dt, sky.clientWidth / 2, sky.clientHeight * 0.36);
  if (got) { if (seen($("lone-way"))) strips.lone.draw(t); if (seen($("line-way"))) strips.line.draw(t); }
  if (!calm) requestAnimationFrame(tick);
}
/** The comparison starts from zero when the visitor comes to it. */
function play() { shown.all = [0, 0]; since = performance.now(); drawn = ""; show(); }
$("go").onclick = () => { $("result").scrollIntoView(); if (!calm) play(); };
new ResizeObserver(() => { wide(); mass(); }).observe($("mass"));
new ResizeObserver(() => { plan(AIS[now.ai]); if (calm) tick(9000); }).observe($("why"));
$("hop").textContent = PLACES.city.ms.toFixed(1); show();
if (!calm) requestAnimationFrame(tick);
follow((block) => { $("alive").hidden = false; $("alive").querySelector("span").textContent = `block ${whole(block)}`; });
