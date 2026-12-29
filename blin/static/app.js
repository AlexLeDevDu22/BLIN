"use strict";
// The display: what the validator streams (its state every second, and every token, check and event).
const $ = (id) => document.getElementById(id);
const num = (v, d = 0) => v == null || !isFinite(v) ? "–" : Number(v).toLocaleString("en", {maximumFractionDigits: d, minimumFractionDigits: d});
const pct = (v) => v == null ? "–" : `${num(v * 100, v < 0.1 ? 1 : 0)}%`;
const size = (mib) => mib >= 1000 ? `${num(mib / 1024, 1)} GB` : `${num(mib)} MB`;
const plural = (n, w) => `${num(n)} ${w}${n === 1 ? "" : "s"}`;
const word = (n) => ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"][n] ?? num(n);
const html = (el, s) => { if (el._s !== s) { el._s = s; el.innerHTML = s; } };  // untouched when equal: keeps focus and animations
const isLive = (d) => d.role !== "offline" && d.role !== "gone";
const devOf = (uid) => S?.devices.find((d) => d.uid === uid && isLive(d)) || S?.devices.find((d) => d.uid === uid);
const nameOf = (uid) => devOf(uid)?.name ?? names.get(uid) ?? "device";
const layerText = (a, b) => b - a === 1 ? `layer ${a + 1}` : `layers ${a + 1} ${b - a === 2 ? "and" : "to"} ${b}`;
let S = null, shown = false;
const names = new Map();

const GLYPHS = {  // small line drawings, about 18 units wide, centered
  laptop: "M-7 -6h14v9h-14z M-9.5 5.5h19",
  phone: "M-4.5 -8h9a1.5 1.5 0 0 1 1.5 1.5v13a1.5 1.5 0 0 1-1.5 1.5h-9a1.5 1.5 0 0 1-1.5-1.5v-13a1.5 1.5 0 0 1 1.5-1.5z M-1 5.5h2",
  tablet: "M-6.5 -8h13a1.5 1.5 0 0 1 1.5 1.5v13a1.5 1.5 0 0 1-1.5 1.5h-13a1.5 1.5 0 0 1-1.5-1.5v-13a1.5 1.5 0 0 1 1.5-1.5z M-1 5.5h2",
  board: "M-8.5 -6h17v12h-17z M-3 -2.5h6v5h-6z M-6.5 -8.5v2.5 M-3.5 -8.5v2.5 M-0.5 -8.5v2.5 M2.5 -8.5v2.5 M5.5 -8.5v2.5",
  desktop: "M-8.5 -7h17v11h-17z M0 4v3.5 M-4.5 7.5h9",
  tower: "M-5 -9h10v18h-10z M-2.5 -5.5h5 M-2.5 -2.5h5 M-1 5h2",
  server: "M-9 -8h18v5h-18z M-9 -2.5h18v5h-18z M-9 3h18v5h-18z M4.5 -5.5h2 M4.5 0h2 M4.5 5.5h2",
  chip: "M-6 -6h12v12h-12z M-2.5 -2.5h5v5h-5z M-3 -9v3 M3 -9v3 M-3 6v3 M3 6v3 M-9 -3h3 M-9 3h3 M6 -3h3 M6 3h3",
};
function kindOf(name) {
  const s = String(name).toLowerCase();
  if (/phone/.test(s)) return "phone";
  if (/tablet|ipad/.test(s)) return "tablet";
  if (/\bpi\b|pi-|raspberry|zero|board/.test(s)) return "board";
  if (/laptop|macbook|notebook/.test(s)) return "laptop";
  if (/server|rack/.test(s)) return "server";
  if (/workstation|studio|tower/.test(s)) return "tower";
  if (/pc|desktop|gaming|mac/.test(s)) return "desktop";
  return "chip";
}
const glyph = (name, uid) => `<svg viewBox="-12 -11 24 22" style="--c:${color(uid)}" aria-hidden="true"><path d="${GLYPHS[kindOf(name)]}"/></svg>`;

// ---------------------------------------------------------------- the lines: question, glass, answer
const stage = new Stage($("glass"), $("light"), $("stage"));
const lanes = [];        // {id, uids, el, focus, hold, times}
const reqs = new Map();  // id -> the request, with the text shown so far
const tags = new Map();  // "lane:uid" -> button
let laneId = 0, intro = null;

function syncLines() {
  const lines = S.validator.paused ? [] : S.lines, left = new Set(lanes), next = [];
  const overlap = (l, line) => line.filter((d) => l.uids.includes(d.uid)).length;
  const order = lines.map((line, i) => [i, Math.max(0, ...lanes.map((l) => overlap(l, line)))]).sort((a, b) => b[1] - a[1]);
  const found = new Map();
  for (const [i] of order) {  // a line keeps its place on screen when only some of its devices change
    const best = [...left].map((l) => [overlap(l, lines[i]), l]).sort((a, b) => b[0] - a[0])[0];
    if (best && best[0]) { left.delete(best[1]); found.set(i, best[1]); }
  }
  lines.forEach((line, i) => {
    const l = found.get(i) || newLane();
    l.uids = line.map((d) => d.uid); l.line = line; l.ready = line.every((d) => d.ready);
    next.push(l);
  });
  next.sort((a, b) => a.id - b.id);
  for (const l of left) { l.el.classList.add("out"); setTimeout(() => l.el.remove(), 500); }
  lanes.splice(0, lanes.length, ...next);
  const sig = JSON.stringify(lanes.map((l) => [l.id, l.line.map((d) => [d.uid, d.l0, d.l1, d.ready, !here(d.uid)])]));
  if (sig !== syncLines.sig || S.n_layer !== stage.n) {
    syncLines.sig = sig;
    stage.set(lanes.map((l) => ({id: l.id, devs: l.line.map((d) => ({...d, gone: !here(d.uid), bad: devOf(d.uid)?.role === "banned"}))})), S.n_layer);
  }
}
const here = (uid) => S.devices.some((d) => d.uid === uid && isLive(d) && d.role !== "banned");
function newLane() {
  const el = document.createElement("article");
  el.className = "lane";
  el.innerHTML = `<div class="q"></div><div class="a"><div class="ans"></div></div>`;
  $("lanes").append(el);
  return {id: ++laneId, el, q: el.firstChild, ans: el.querySelector(".ans"), focus: null, hold: 0};
}

stage.onLayout = () => {
  const c = stage.cols;
  if (!c) return;
  for (const k of ["q", "a", "above", "below"]) $("stage").style.setProperty(`--${k}`, `${c[k]}px`);
  $("stage").style.setProperty("--stage-h", `${Math.max(1, lanes.length) * (c.narrow ? 400 : 290)}px`);
  const used = new Set();
  for (const L of stage.lanes) {
    const l = lanes.find((x) => x.id === L.id);
    if (!l) continue;
    l.el.style.setProperty("--lines", clamp(Math.floor((2 * (L.cy - L.top) - 62) / (1.18 * clamp(innerWidth * 0.0142, 18, 28))), 2, 5));
    l.el.classList.toggle("short", !c.narrow && L.cy - L.top < 75);
    l.el.style.top = `${L.top}px`; l.el.style.height = `${c.narrow ? L.h : 2 * (L.cy - L.top)}px`;  // centred on the glass
    for (const d of L.devs) {
      const key = `${L.id}:${d.uid}`;
      used.add(key);
      let t = tags.get(key);
      if (!t) { t = document.createElement("button"); t.type = "button"; t.addEventListener("click", () => openCard(d.uid)); $("tags").append(t); tags.set(key, t); }
      t.style.transform = `translate(${d.cx}px, ${L.rail + 12}px) translateX(-50%)`;
      const n = plural(d.l1 - d.l0, "layer") + (d.l1 === S.n_layer ? " + output" : "");
      t.className = `tag${d.x1 - d.x0 < 74 ? " tiny" : L.compact ? " compact" : ""}${marks.get(d.uid) ? ` ${marks.get(d.uid)}` : ""}`;
      html(t, `${glyph(nameOf(d.uid), d.gone ? null : d.uid)}<b>${esc(nameOf(d.uid))}</b><small>${d.bad ? "thrown out" : d.gone ? "unplugged" : d.ready ? n : `loading ${n}`}</small>`);
    }
  }
  for (const [k, t] of tags) if (!used.has(k)) { t.remove(); tags.delete(k); }
  const first = stage.lanes[0];
  $("spine").hidden = !first || c.narrow;
  if (first) { $("spine").style.left = `${first.x0}px`; $("spine").style.top = `${first.top + 6}px`; }
  $("slow").hidden = !first || calm.matches;
  const G = stage.heroGeometry();
  $("hero").style.top = `${G.y + G.ph / 2 + 24}px`;
};

const onLane = (r, l) => r.status === "running" && r.chain && r.chain.length === l.uids.length && r.chain.every((u, i) => u === l.uids[i]);
function tick() {  // which question each line shows, and the others it works on at the same time
  if (!S || !shown) return;
  const now = performance.now(), all = [...reqs.values()];
  // your question stays in sight while it looks for a line, or moves to another one
  const moving = all.find((r) => r.kind === "user" && r.status === "running" && !lanes.some((l) => onLane(r, l)));
  for (const l of lanes) {
    const run = all.filter((r) => onLane(r, l) || r === moving && l === lanes[0]), mine = run.find((r) => r.kind === "user");
    const cur = reqs.get(l.focus);
    if (mine && l.focus !== mine.id) focus(l, mine);
    else if (cur?.status === "running" && !run.includes(cur)) focus(l, null);  // it went on on another line
    else if (cur && run.includes(cur)) l.hold = now + (cur.kind === "user" ? 5000 : 1400);  // leave time to read the end
    else if ((!cur || now > l.hold) && run.length) focus(l, run.reduce((a, b) => b.tokens < a.tokens ? b : a));
    else if (cur && now > l.hold + 9000) focus(l, null);
    const r = reqs.get(l.focus), others = run.filter((x) => x !== r).sort((a, b) => a.id - b.id);
    html(l.q, r ? `${r.kind === "user" ? `<span class="yours">${S.validator.operator ? "Your question" : "A person asks"}</span>` : ""}<p class="fade" data-id="${r.id}">${esc(r.prompt)}</p>
      <div class="more"></div>` : `<p class="wait">${l.ready ? "Ready for a question" : "The devices load their layers"}</p>`);
    const more = l.q.querySelector(".more");
    if (more) html(more, others.length ? others.map((x) => `<i class="${x.kind === "user" ? "me" : ""}" style="--p:${Math.min(100, 5 * Math.round(x.tokens / 64 * 20))}%"></i>`).join("") + `<span>${others.length} more question${others.length > 1 ? "s" : ""}</span>` : "");
    l.ans.classList.toggle("live", !!r && r.status === "running");
  }
}
setInterval(tick, 200);
function focus(l, r) { l.focus = r?.id ?? null; l.hold = performance.now() + 1400; write(l, r); }
function write(l, r, last = "") {
  const t = md(r?.text ?? ""), end = t.match(/(?:<\/[a-z0-9]+>)*$/)[0], body = t.slice(0, t.length - end.length), word = esc(last.trim());
  // the word that just came lights up, inside the paragraph or the list it belongs to
  l.ans.innerHTML = word && body.endsWith(word) ? `${body.slice(0, -word.length)}<span class="new">${word}</span>${end}` : t;
  const over = l.ans.scrollHeight > l.ans.clientHeight + 4;
  l.ans.classList.toggle("full", over);
  if (over) l.ans.scrollTop = l.ans.scrollHeight;
}
function keep(e) {  // a request, from the state or as it changes
  const r = reqs.get(e.id);
  if (!r) return reqs.set(e.id, {...e, text: e.text || "", tokens: e.tokens || 0});
  const {text, tokens, ...rest} = e;
  Object.assign(r, rest);
  if (e.status !== "running" && e.text && !r.final) { r.final = true; setTimeout(() => { r.text = e.text; const l = lanes.find((x) => x.focus === r.id); if (l) write(l, r); }, 1300); }
}
function onToken(p) {
  const r = reqs.get(p.req), l = lanes.find((x) => p.chain && x.uids.length === p.chain.length && x.uids.every((u, i) => u === p.chain[i]));
  if (r) { r.tokens += 1; r.chain = p.chain; }
  const on = !!l && l.focus === p.req;
  const ms = l ? stage.token(p.chain, p.detail, {focus: on, gold: p.kind === "user", text: p.text}) : 0;
  if (!r || r.final) return;
  const now = performance.now();
  r.due = Math.max(r.due || 0, now + ms);  // a faster token never overtakes the one before it
  (r.next = r.next || []).push(p.text);  // first in, first out: two timers due together may fire in any order
  setTimeout(() => { const text = r.next.shift(); if (r.final) return; r.text += text; if (l?.focus === r.id) write(l, r, text); }, r.due - now);
}

// ---- follow one word, in slow motion
$("slow").addEventListener("click", () => follow(!stage.follow));
function follow(on) {
  const l = lanes.find((x) => reqs.get(x.focus)?.kind === "user") || lanes[0];
  stage.follow = on && l ? {lane: l.id, spark: null} : null;
  if (on) stage.sparks = []; else { stage.sparks = stage.sparks.filter((s) => !s.slow); $("bubble").hidden = true; }
  stage.dirty = true;
  $("slow").setAttribute("aria-pressed", !!stage.follow);
  $("slow").textContent = stage.follow ? "Back to full speed" : "Follow one word";
}
stage.onCaption = (s, at) => {
  const b = $("bubble");
  if (!s || !at) { b.hidden = true; return; }
  const d = s.detail[at.j], dev = d && s.L.devs[at.j];
  const text = at.at === "end" ? `${esc(tokenText(s.text))}<small>written after ${num(s.real)} ms</small>`
    : at.at === "gate" ? (at.j ? `The validator takes the result<small>and hands it to the ${esc(nameOf(d.uid))}, ${num(d.ms - d.compute)} ms on the network</small>` : `The question so far<small>goes to the ${esc(nameOf(d.uid))}</small>`)
    : `The ${esc(nameOf(d.uid))} runs ${layerText(dev.l0, dev.l1)}<small>${num(d.compute, 1)} ms of work</small>`;
  b.hidden = false; html(b, text);
  const x = clamp(at.x, 160, stage.w - 160), y = Math.max(s.L.cy - s.L.ph / 2 - 26 - b.offsetHeight, 2);
  b.style.transform = `translate(${x}px, ${y}px) translateX(-50%)`;
};
const tokenText = (t) => t.trim() ? `“${t.trim()}”` : "a line break";

// ---------------------------------------------------------------- the figures
function renderTop() {
  const serving = new Set(S.lines.flat().filter((d) => here(d.uid)).map((d) => d.uid)).size, V = S.validator;
  html($("subnet"), `Subnet ${num(S.testnet_netuid).replace(",", "")} <span>on Bittensor testnet</span>`);
  $("headline").textContent = serving ? `One AI model, running on ${word(serving)} machine${serving === 1 ? "" : "s"}` : "One AI model, ready to run on many machines";
  const most = Math.max(0, ...S.devices.filter(isLive).map((d) => d.mem_mib || 0));
  html($("subline"), `<b>${esc(S.model_name)}</b> needs ${size(S.need_mib)} of memory. ` + (most && most < S.need_mib ? `The largest machine here gives ${size(most)}. ` : "")
    + "BLIN cuts the model into layers, each machine runs a few, and together they answer.");
  const running = V.paused ? 0 : S.requests.filter((r) => r.status === "running").length;
  count($("at-once"), running);
  html($("at-once-what"), V.paused ? "questions: the<br>network is stopped" : `question${running === 1 ? "" : "s"} answered<br>at the same time`);
  $("model-name").textContent = S.model_name;
  $("model").querySelector("small").textContent = S.models.length > 1 ? `one of ${S.models.length} here` : "one of many";
  const host = esc((S.host || "").split(",")[0]), chip = esc((S.host || "").split(",")[1] || "").trim();
  conn("up", `${V.demo ? `Live simulation${host ? ` on one ${host}` : ""}` : "Live"}, block ${num(S.block)}`);
  html($("foot"), V.demo ? `A simulation to explore the subnet: ${host ? `one <b>${host}</b>${chip ? ` (${chip})` : ""}` : "one computer"} plays the part of every device here, on a local copy of the Bittensor chain, so speeds are far below those of real devices.`
    : `The real network: every device above is a real one, on Bittensor testnet (block ${num(S.block)}). Test tokens have no value.`);
}
function count(el, to) {  // numbers glide to their new value
  const from = el._v ?? 0, t0 = performance.now();
  el._v = to;
  const step = (t) => { const k = calm.matches ? 1 : Math.min((t - t0) / 800, 1); if (el._v !== to) return; el.textContent = num(from + (to - from) * k); if (k < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}
function renderHero() {
  const on = !lanes.length || !shown, V = S.validator;
  $("hero").classList.toggle("on", on);
  if (on) html($("hero"), `<b>${esc(S.model_name)}: ${S.n_layer} layers, ${size(S.need_mib)}</b><span>${!shown ? "Too big for any device here. Not for all of them together." : V.paused ? "The network is stopped: no device holds any layer." : "Waiting for devices to share it"}</span>`);
}
function renderBench() {  // a device is never idle without a reason on screen
  const inLine = new Set(lanes.flatMap((l) => l.uids));
  const why = {new: "joined", probing: "the validator measures its speed", loading: "loading its layers", standby: "getting its layers", failed: "could not load its layers", banned: "caught cheating: no pay, out"};
  const list = S.validator.paused ? [] : S.devices.filter((d) => isLive(d) && !inLine.has(d.uid));
  html($("bench"), list.map((d) => `<li class="${d.role === "banned" ? "caught" : d.role === "failed" ? "" : "busy"}" style="--c:${color(d.uid)}">${glyph(d.name, d.uid)}<b>${esc(d.name)}</b>${why[d.role] || ""}</li>`).join(""));
}

// ---------------------------------------------------------------- checks
const marks = new Map();  // uid -> "checking" | "good" | "bad", shown next to its name
let checkHold = 0, nextCheck = null, sayVerdict = null;
function mark(uid, m, ms) {
  if (m) marks.set(uid, m); else marks.delete(uid);
  for (const [k, t] of tags) if (+k.split(":")[1] === uid) { t.classList.remove("checking", "good", "bad"); if (m) t.classList.add(m); }
  if (ms) setTimeout(() => { if (marks.get(uid) === m) mark(uid, null); }, ms);
}
function onAudit(a) {
  if (a.status === "running") return mark(a.uid, "checking", 30000);
  mark(a.uid, {pass: "good", fail: "bad"}[a.status] || null, a.status === "fail" ? 12000 : 2600);
  if (!a.sent || !["pass", "fail"].includes(a.status)) return;
  const wait = a.status === "fail" ? 0 : checkHold - performance.now();
  clearTimeout(nextCheck);
  if (wait <= 0) drawCheck(a); else nextCheck = setTimeout(() => drawCheck(a), wait);
}
const figure = (v) => `${v < 0 ? "−" : ""}${Math.abs(v).toFixed(Math.abs(v) < 9.95 ? 2 : 1)}`;
function drawCheck(a, quiet) {  // a few of the numbers the device sent, over the same ones found by the validator
  const bad = a.status === "fail", who = esc(a.name ?? nameOf(a.uid)), n = clamp(Math.floor(($("pairs").clientWidth - 170) / 48), 3, 8), still = quiet || calm.matches;
  checkHold = performance.now() + (bad ? 14000 : 4200);
  const at = a.sent.map((v, i) => [Math.max(Math.abs(v), Math.abs(a.found[i])), i]).sort((x, y) => y[0] - x[0]).slice(0, n).map((x) => x[1]).sort((x, y) => x - y);
  const same = (i) => !bad || Math.abs(a.sent[i] - a.found[i]) <= 0.15 * Math.max(Math.abs(a.sent[i]), Math.abs(a.found[i]));
  const cells = (list) => at.map((i, k) => `<i class="${same(i) ? "" : "off"}" style="--k:${k}">${figure(list[i])}</i>`).join("");
  $("pairs").className = `pairs${still ? " still" : ""}`;
  $("pairs").style.setProperty("--n", at.length);
  $("pairs").innerHTML = `<b>${glyph(a.name ?? nameOf(a.uid), a.uid)}The ${who} sent</b>${cells(a.sent)}<b><svg viewBox="-12 -11 24 22" aria-hidden="true"><ellipse rx="4.5" ry="10"/></svg>The validator finds</b>${cells(a.found)}`
    + `<b></b>${at.map((i, k) => `<em class="${same(i) ? "" : "off"}" style="--k:${k}">${same(i) ? "✓" : "✕"}</em>`).join("")}`;
  const v = $("verdict");
  v.className = "verdict"; v.textContent = "The validator secretly does the same work again.";
  clearTimeout(sayVerdict);  // a caught cheater interrupts the check on screen: not its sentence over these numbers
  sayVerdict = setTimeout(() => {
    v.className = `verdict ${a.status}`;
    v.innerHTML = bad ? `Made-up numbers: the ${who} earns nothing and is thrown out.` : `Same numbers: the ${who} really did its work.`;
  }, still ? 0 : 2100);
}

// ---------------------------------------------------------------- load: N questions at once against one after the other
function renderLoad() {
  const svg = $("curve"), W = svg.clientWidth, H = svg.clientHeight, c = S.curve, P = c?.points || [];
  html($("load-note"), !c ? (S.validator.operator ? `<button type="button" id="measure">Measure it now</button>` : "not measured yet")
    : !c.done ? "measuring" : S.validator.operator ? `<button type="button" id="measure">Measure again</button>` : "measured on this network");
  if (!W) return;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  if (P.length < 2) return html(svg, `<text x="0" y="${H / 2}">${c ? "Asking one question, then several at once" : "Ask one question, then several at once"}</text>`);
  const one = P[0].s, last = P.at(-1), L = 30, R = W - 8, B = H - 34, T = 20, x = (n) => L + (n - 1) / (last.n - 1) * (R - L), y = (s) => B - s / (last.n * one) * (B - T);
  const line = P.map((p) => `${x(p.n)} ${y(p.s)}`).join("L"), best = P.filter((p) => p.s < one * 1.25).at(-1);
  if (P.length > 4 && best.n > 1) document.querySelector("#load h3").textContent = `${word(best.n)[0].toUpperCase()}${word(best.n).slice(1)} questions in the time of one`;
  html(svg, `<path d="M${line}L${x(last.n)} ${y(last.n * one)}L${x(1)} ${y(one)}Z" class="saved"/>
    <path d="M${x(1)} ${B}H${R}" class="axis"/><path d="M${x(1)} ${y(one)}L${x(last.n)} ${y(last.n * one)}" class="queue"/><path d="M${line}" class="real"/>
    ${P.map((p) => `<circle cx="${x(p.n)}" cy="${y(p.s)}" r="4"><title>${plural(p.n, "question")} at once: ${num(p.s, 1)} s, against ${num(p.n * one, 1)} s one after the other</title></circle>`).join("")}
    ${P.filter((p, i) => !i || x(p.n) - x(P[i - 1].n) > 20).map((p) => `<text x="${x(p.n)}" y="${B + 16}" text-anchor="middle">${p.n}</text>`).join("")}
    <text x="${(L + R) / 2}" y="${H - 2}" text-anchor="middle">questions asked at the same moment</text>
    <text x="${x(last.n) - 8}" y="${y(last.n * one) + 4}" text-anchor="end">one after the other: ${num(last.n * one)} s</text>
    <text x="${x(last.n)}" y="${y(last.s) - 12}" text-anchor="end" class="strong">together, on BLIN: ${num(last.s)} s</text>`);
  $("curve-table").textContent = P.map((p) => `${plural(p.n, "question")}: ${num(p.s, 1)} s together, ${num(p.n * one, 1)} s one after the other`).join("; ");
}
$("load").addEventListener("click", (e) => { if (e.target.id === "measure") tell("curve", {}); });

// ---------------------------------------------------------------- the models this network is made for
const MODELS = fetch("static/models.json").then((r) => r.json());
$("model").addEventListener("click", async () => {
  const badge = {running: "Running in this test", ready: "Cut checked on a tiny copy"}, devices = (m) => Math.ceil(m.layers / Math.min(m.layers, Math.floor(88 / (m.gb / m.layers))));
  const menu = S.models.length > 1 ? `<h3>Running on this network now</h3><ul class="here">${S.models.map((m) => `<li><b><a href="${esc(m.url)}">${esc(m.name)}</a></b>
      <span>${plural(m.machines, "machine")} in ${plural(m.lines, "line")}</span><strong>${num(m.tok_s)}<small>tokens/s</small></strong></li>`).join("")}</ul>`
    : S.main ? `<p>This relay runs one model of the network. <a href="${esc(S.main)}">See them all</a></p>` : "";
  $("library").innerHTML = `${menu}<h3 id="library-title">Every open model is made of layers</h3><p>This test runs a small one, on few machines. The split is the same for the largest in the world.</p>
    <ul>${(await MODELS).map((m) => `<li class="${m.status}"><svg viewBox="0 0 ${93 * 4} 26" preserveAspectRatio="xMinYMid meet" aria-hidden="true">${Array.from({length: m.layers}, (_, i) => `<path d="M${i * 4} 5l3-4v20l-3 4z"/>`).join("")}</svg>
      <b>${esc(m.name)}</b><span>${esc(m.by)}, ${m.layers} layers, ${num(m.gb, m.gb < 10 ? 1 : 0)} GB</span><em>${badge[m.status]}</em><strong>${num(devices(m))}<small>machine${devices(m) > 1 ? "s" : ""}</small></strong></li>`).join("")}</ul>
    <p class="note">Machines with a 96 GB graphics card needed to hold it, if each lends 88 GB.</p><form method="dialog"><button>Close</button></form>`;
  $("library").showModal();
});
$("library").addEventListener("click", (e) => { if (e.target === $("library")) $("library").close(); });

// ---------------------------------------------------------------- pay
let lastWeights = null;
function renderPay() {
  const W = $("flows").clientWidth, H = $("flows").clientHeight;
  html($("check-count"), `<b>${num(S.stats.audits - S.stats.caught)}</b> checks passed, <b>${num(S.stats.caught)}</b> cheater${S.stats.caught === 1 ? "" : "s"} caught`
    + (S.validators || []).map((v) => `<br><b>${num(v.checked)}</b> of them checked again by another validator, on its own computer: <b>${num(v.agreed)}</b> with the same verdict`).join(""));
  const wb = S.stats.weights_block;
  html($("chain-note"), wb ? `written on the Bittensor chain at block <b>${num(wb)}</b>` : "written on the Bittensor chain after the first checks");
  if (wb && lastWeights && wb !== lastWeights) { $("chain-note").classList.add("flash"); setTimeout(() => $("chain-note").classList.remove("flash"), 2500); }
  lastWeights = wb;
  if (!W) return;
  const at = new Map(lanes.flatMap((l) => l.uids).map((u, i) => [u, i]));
  const list = S.devices.filter((d) => isLive(d) && d.compute_share).sort((a, b) => (at.get(a.uid) ?? 99) - (at.get(b.uid) ?? 99));
  const give = list.reduce((s, d) => s + d.compute_share, 0), get = list.reduce((s, d) => s + (d.pay_share || 0), 0);
  $("flows").setAttribute("viewBox", `0 0 ${W} ${H}`);
  if (!give) return html($("flows"), "");
  const bar = clamp(H * 0.2, 26, 36), y0 = 22, y1 = H - 22 - bar, gap = 3, room = W - gap * (list.length - 1);
  let a = 0, b = 0, out = `<text x="0" y="14">Computing power each device has</text><text x="0" y="${H - 4}">${get ? "Rewards each device gets for its layers" : "Rewards start after three passed checks"}</text>`;
  for (const d of list) {
    const w0 = d.compute_share / give * room, w1 = get ? d.pay_share / get * room : 0, c = color(d.uid), m = (y0 + bar + y1) / 2;
    const label = (x, w, y, v) => { const full = `${d.name} ${pct(v)}`, t = w > full.length * 8.2 + 14 ? full : w > 44 ? pct(v) : ""; return t ? `<text class="name" x="${x + w / 2}" y="${y + bar / 2 + 5}" text-anchor="middle">${esc(t)}</text>` : ""; };
    out += `<g><title>${esc(d.name)}: ${pct(d.compute_share / give)} of the computing power, ${pct(get ? d.pay_share / get : 0)} of the rewards, busy ${pct(d.busy_share)} of the time</title>`;
    if (w1 > 0.5) out += `<path d="M${a} ${y0 + bar}C${a} ${m} ${b} ${m} ${b} ${y1}H${b + w1}C${b + w1} ${m} ${a + w0} ${m} ${a + w0} ${y0 + bar}Z" fill="${c}" opacity=".2"/><rect x="${b}" y="${y1}" width="${w1}" height="${bar}" rx="3" fill="${c}"/>${label(b, w1, y1, d.pay_share / get)}`;
    out += `<rect x="${a}" y="${y0}" width="${w0}" height="${bar}" rx="3" fill="${c}"/>${label(a, w0, y0, d.compute_share / give)}</g>`;
    a += w0 + gap; b += w1 ? w1 + gap : 0;
  }
  if (!get) out += `<rect x=".5" y="${y1}" width="${W - 1}" height="${bar}" rx="3" fill="none" stroke="#2C4162" stroke-dasharray="4 5"/>`;
  html($("flows"), out);
  $("pay-table").textContent = list.map((d) => `${d.name}: ${pct(d.compute_share)} of the power, ${pct(d.pay_share)} of the rewards, busy ${pct(d.busy_share)} of the time`).join("; ");
}

// ---------------------------------------------------------------- one device, up close
function openCard(uid) {
  const d = devOf(uid);
  if (!d) return;
  const rows = [["Holds", d.layers ? layerText(...d.layers) + (d.layers[1] === S.n_layer ? " and the output" : "") : "nothing yet"],
    ["Memory it gives", size(d.mem_mib)], ["Time per layer", d.unit_ms ? `${num(d.unit_ms, 1)} ms` : "not measured yet"], ["Network delay", d.rtt_ms ? `${num(d.rtt_ms)} ms` : "–"],
    ["Busy", pct(d.busy_share)], ["Checks passed", num(d.audits_ok)], ["Share of the rewards", d.probation ? `unpaid, ${plural(d.probation, "check")} to go` : pct(d.pay_share)],
    ["Weight on the chain", d.weight == null ? "–" : num(d.weight, 3)], ["Miner number (UID)", num(d.uid % 10001)]];
  $("card").innerHTML = `<h3 id="card-name">${glyph(d.name, d.uid)}${esc(d.name)}</h3><dl>${rows.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("")}</dl><form method="dialog"><button>Close</button></form>`;
  $("card").showModal();
}
$("card").addEventListener("click", (e) => { if (e.target === $("card")) $("card").close(); });

// ---------------------------------------------------------------- modes and the live stream
function mode(lab) {
  document.body.classList.toggle("in-lab", lab);
  $("lab").hidden = !lab;
  $("mode-lab").setAttribute("aria-pressed", lab); $("mode-live").setAttribute("aria-pressed", !lab);
  history.replaceState(null, "", lab ? "#lab" : location.pathname);
}
$("mode-lab").addEventListener("click", () => mode(true));
$("mode-live").addEventListener("click", async () => {  // the display is meant to run: it starts what is stopped
  mode(false);
  if (S?.validator.paused) await tell("pause", {on: false});
  if (S && !S.validator.testing) await tell("testing", {on: true});
});
async function tell(path, body) {  // a setting of the validator; returns its refusal, if any
  try {
    const r = await fetch(`api/${path}`, {method: "POST", headers: {"content-type": "application/json"}, body: JSON.stringify(body)});
    if (r.ok) return "";
    const d = (await r.json().catch(() => ({}))).detail;
    return typeof d === "string" ? d : `error ${r.status}`;
  } catch { return "the validator does not answer"; }
}
mode(location.hash === "#lab");

function render(s) {
  if (S && S.ui !== s.ui) return location.reload();  // the validator was updated
  const first = !S;
  S = s;
  s.devices.map((d) => d.uid).sort((a, b) => a - b).forEach(color);  // the same colours whoever came back or left
  S.devices.forEach((d) => names.set(d.uid, d.name));
  S.requests.forEach(keep);
  if (reqs.size > 80) for (const id of [...reqs.keys()].sort((a, b) => a - b).slice(0, reqs.size - 60)) reqs.delete(id);
  if (first) {  // open on the whole model, then let it split
    document.body.classList.remove("booting");
    stage.set([], S.n_layer);
    if (S.last_audit?.sent) drawCheck(S.last_audit, true);
    setTimeout(() => { shown = true; render(S); }, S.lines.length && !calm.matches ? 2200 : 0);
  }
  if (shown) syncLines();
  renderTop(); renderHero(); renderBench(); renderPay(); renderLoad();
  window.renderLab?.();
}
function conn(cls, text) { $("conn").className = `conn ${cls}`; $("conn").textContent = text; }
function listen(path, on, first) {  // messages "kind\n{json}" from the validator, until either side closes
  const ws = new WebSocket(new URL(path, location.href).href.replace(/^http/, "ws"));
  if (first) ws.onopen = () => ws.send(JSON.stringify(first));
  ws.onmessage = (e) => { const i = e.data.indexOf("\n"); on(e.data.slice(0, i), JSON.parse(e.data.slice(i + 1))); };
  return new Promise((end) => { ws.onclose = end; });
}
const heard = {state: render, request: keep, pulse: onToken, audit: onAudit, curve: (c) => { S.curve = c; renderLoad(); }, event: (e) => { S.events.push(e); window.renderLog?.(); }};
function connect() {
  listen("api/live", (kind, d) => { if (S || kind === "state" || kind === "request") heard[kind]?.(d); }).then(() => { conn("down", "Reconnecting"); setTimeout(connect, 2000); });
}
connect();
