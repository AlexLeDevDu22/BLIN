"use strict";
// The Lab: your own question, your own devices, your own lines.
const PRESETS = {
  "Workstation": {slow: 1.5, mem_mib: 960, rtt_ms: 5}, "GPU server": {slow: 2, mem_mib: 960, rtt_ms: 15},
  "CPU server": {slow: 4, mem_mib: 960, rtt_ms: 5}, "Mini PC": {slow: 3, mem_mib: 768, rtt_ms: 35},
  "Old server": {slow: 16, mem_mib: 576, rtt_ms: 10},
};
let rigs = [], editing = null, labAt = 0, labBusy = false, asking = false;
let mine = new Map(), composing = false;  // device name -> line number (0: none), while composing lines by hand
const specText = (d) => `${d.slow === 1 ? "full speed" : `${num(d.slow, d.slow % 1 ? 1 : 0)}× slower`}, ${size(d.mem_mib)}${d.cheat ? ", cheats" : ""}`;

for (const t of ["ask", "devices", "log"]) $(`tab-${t}`).addEventListener("click", () => tab(t));
function tab(name) {
  for (const t of ["ask", "devices", "log"]) { $(`pane-${t}`).hidden = t !== name; $(`tab-${t}`).setAttribute("aria-selected", t === name); }
  if (name === "log") renderLog();
}
window.renderLog = () => {
  if ($("pane-log").hidden || $("lab").hidden) return;
  html($("log"), S.events.slice(-40).reverse().map((e) => `<li class="${esc(e.kind)}"><time>${new Date(e.t * 1000).toLocaleTimeString("en-GB")}</time><span>${esc(e.text)}</span></li>`).join(""));
};

window.renderLab = () => {
  if ($("lab").hidden) return;
  const V = S.validator, held = S.devices.some((d) => isLive(d) && d.layers);
  document.querySelector(".switches").hidden = !V.operator;
  $("lab-off").hidden = V.lab; $("rig-row").hidden = !V.lab || !$("rig").hidden;
  if (!$("testing").disabled || V.paused) $("testing").checked = V.testing;
  if (!$("running").disabled) $("running").checked = !V.paused;
  $("running-note").textContent = !V.paused ? "" : held ? "Freeing the memory" : "Stopped: every device has freed its memory";
  $("testing").disabled = V.paused;
  $("testing-note").textContent = V.testing && !V.paused ? "The validator keeps every line full, as real demand would" : "";
  $("mine").disabled = V.paused || V.testing;
  if (V.testing) composing = false;
  $("mine").checked = composing || V.manual;
  $("mine-note").textContent = V.testing ? "Turn automatic questions off first" : "";
  $("send").disabled = asking || V.paused;
  if (!asking) $("send").textContent = V.paused ? "Network stopped" : "Ask the network";
  if (document.activeElement !== $("line")) html($("line"), `<option value="">the fastest line</option>` + lanes.map((l, i) => `<option value="${l.uids}"${$("line").value === String(l.uids) ? " selected" : ""}>line ${i + 1}: ${esc(l.uids.map(nameOf).join(", "))}</option>`).join(""));
  if (V.lab && !labBusy && Date.now() - labAt > 5000) loadRigs();
  renderLog();
};
async function loadRigs() {
  labAt = Date.now();
  try {
    const r = await fetch("api/lab");
    if (r.ok) { rigs = (await r.json()).sort((a, b) => a.name < b.name ? -1 : 1); drawRigs(); }
  } catch { /* the next state tries again */ }
}
function drawRigs() {
  const pick = $("mine").checked, off = labBusy ? " disabled" : "";
  const btn = (d, act, text) => `<button type="button" data-act="${act}" data-name="${esc(d.name)}" aria-label="${text} ${esc(d.name)}"${off}>${text}</button>`;
  html($("rigs"), rigs.map((d) => `<li class="${d.running ? "" : "off"}">${glyph(d.name, S.devices.find((x) => x.name === d.name)?.uid)}<b>${esc(d.name)}</b>${d.running ? btn(d, "unplug", "Unplug") : btn(d, "plug", "Plug in")}${btn(d, "edit", "Change")}
    <span class="spec">${d.running ? "" : "Unplugged. "}${specText(d)}</span>
    ${pick && d.running ? `<select data-line="${esc(d.name)}" aria-label="Line of ${esc(d.name)}">${["No line", "Line 1", "Line 2", "Line 3", "Line 4"].map((t, i) => `<option value="${i}"${(mine.get(d.name) || 0) === i ? " selected" : ""}>${t}</option>`).join("")}</select>` : ""}</li>`).join(""));
  $("mine-ok").hidden = !pick;
  $("mine-ok").disabled = $("rig-add").disabled = $("rig-ok").disabled = labBusy;
}
function labSay(text, bad = false) { $("lab-note").textContent = text; $("lab-note").classList.toggle("bad", bad); }
async function labDo(path, body, doing, done) {
  labBusy = true;
  labSay(doing);
  drawRigs();
  const why = await tell(`lab${path}`, body);
  labSay(why ? `That did not work: ${why}.` : done, !!why);
  labBusy = false;
  await loadRigs();
  return !why;
}

// ---- add or change a device
function rigValues(d) {
  $("rig-slow").value = d.slow; $("rig-mem").value = d.mem_mib; $("rig-rtt").value = d.rtt_ms;
  rigLabels();
}
function rigLabels() {
  const slow = +$("rig-slow").value;
  $("o-slow").textContent = slow === 1 ? "as fast as this computer" : `${slow}× slower than this computer`;
  $("o-mem").textContent = size(+$("rig-mem").value);
  $("o-rtt").textContent = `${$("rig-rtt").value} ms`;
}
function rigName(base) {
  const b = base.toLowerCase().replace(/[^a-z0-9]+/g, "-");
  for (let i = 1; ; i++) if (!rigs.some((d) => d.name === (i > 1 ? `${b}-${i}` : b))) return i > 1 ? `${b}-${i}` : b;
}
function openRig(d) {
  editing = d;
  $("rig").hidden = false; $("rig-row").hidden = true;
  $("rig-kind").hidden = !!d; $("rig-remove").hidden = !d;
  $("rig-name").readOnly = !!d;
  $("rig-cheat").checked = !!d?.cheat;
  $("rig-ok").textContent = d ? "Apply and restart it" : "Add to the network";
  if (d) { $("rig-name").value = d.name; rigValues(d); }
  else { $("rig-preset").value = "Mini PC"; $("rig-name").value = rigName("Mini PC"); rigValues(PRESETS["Mini PC"]); }
  $(d ? "rig-slow" : "rig-preset").focus();
  $("rig").scrollIntoView({block: "nearest"});
}
function closeRig() { $("rig").hidden = true; $("rig-row").hidden = false; editing = null; }
$("rig-preset").innerHTML = Object.keys(PRESETS).map((k) => `<option>${k}</option>`).join("");
$("rig-preset").addEventListener("change", (e) => { rigValues(PRESETS[e.target.value]); $("rig-name").value = rigName(e.target.value); });
$("rig").addEventListener("input", rigLabels);
$("rig-add").addEventListener("click", () => openRig(null));
$("rig-cancel").addEventListener("click", closeRig);
$("rig").addEventListener("submit", async (e) => {
  e.preventDefault();
  const d = {name: $("rig-name").value, slow: +$("rig-slow").value, mem_mib: +$("rig-mem").value,
             rtt_ms: +$("rig-rtt").value, cheat: $("rig-cheat").checked};
  if (!editing && rigs.some((x) => x.name === d.name)) return labSay(`${d.name} already exists: pick another name.`, true);
  if (!await labDo("", d, `${editing ? "Restarting" : "Adding"} ${d.name}`, `${d.name} is joining`)) return;
  closeRig();
  if (d.cheat && !S.validator.testing) await tell("testing", {on: true});  // only checks catch a cheater
});
$("rigs").addEventListener("click", (e) => {
  const b = e.target.closest("button"), d = b && rigs.find((x) => x.name === b.dataset.name);
  if (!d) return;
  if (b.dataset.act === "edit") return openRig(d);
  const [doing, done] = {unplug: ["Unplugging", "is unplugged"], plug: ["Plugging in", "is back"]}[b.dataset.act];
  labDo(`/${d.name}/${b.dataset.act}`, {}, `${doing} ${d.name}`, `${d.name} ${done}`);
});
$("rig-remove").addEventListener("click", async () => {
  const {name} = editing;
  if (await labDo(`/${name}/remove`, {}, `Removing ${name}`, `${name} removed`)) closeRig();
});

// ---- switches, and lines chosen by hand
async function flip(box, path, body, then) {
  const on = box.checked;
  box.disabled = true;  // the live state must not flip it back while the change is on its way
  const why = await tell(path, body(on));
  box.disabled = false;
  if (why) { box.checked = !on; labSay(why, true); } else then(on);
  renderLab();
}
$("running").addEventListener("change", (e) => flip(e.target, "pause", (on) => ({on: !on}), (on) => { S.validator.paused = !on; }));
$("testing").addEventListener("change", (e) => flip(e.target, "testing", (on) => ({on}), (on) => { S.validator.testing = on; }));
$("mine").addEventListener("change", async (e) => {
  if (e.target.checked) {  // start from the lines on screen
    composing = true;
    mine = new Map(lanes.flatMap((l, i) => l.uids.map((u) => [nameOf(u), i + 1])));
    labSay("Choose a line for each device");
  } else {
    composing = false;
    const why = S.validator.manual ? await tell("lines", {lines: null}) : "";
    if (!why) S.validator.manual = false;
    labSay(why, !!why);
  }
  drawRigs();
});
$("rigs").addEventListener("change", (e) => { if (e.target.dataset.line) mine.set(e.target.dataset.line, +e.target.value); });
$("mine-ok").addEventListener("click", async () => {
  const lines = [1, 2, 3, 4].map((k) => S.devices.filter((d) => isLive(d) && mine.get(d.name) === k).map((d) => d.uid)).filter((l) => l.length);
  if (!lines.length) return labSay("Put at least one device on a line", true);
  const why = await tell("lines", {lines});
  labSay(why || "Devices load their new layers", !!why);
  if (!why) { S.validator.manual = true; composing = false; }
});

// ---- your question
function sameText(a, b) {
  const x = a.token_ids || [], y = b.token_ids || [], n = Math.min(x.length, y.length);
  let i = 0;
  while (i < n && x[i] === y[i]) i++;
  return i === n && x.length === y.length ? "The same answer, token for token: splitting the model changed nothing."
    : `The same first ${i} tokens, then the wording drifts: devices round numbers slightly differently, and one different token changes the rest.`;
}
$("prompt").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("ask").requestSubmit(); } });
$("ask").addEventListener("submit", async (e) => {
  e.preventDefault();
  const prompt = $("prompt").value.trim();
  if (!prompt) return $("prompt").focus();
  if (asking) return;
  const compare = $("compare").checked, out = $("answer"), notes = [];
  const meta = (s) => { $("answer-meta").innerHTML = s + notes.map((n) => `<span>${n}</span>`).join(""); };
  const speed = (r) => `${plural(r.tokens, "token")} at ${num(r.decode_tok_s, 1)} per second`;
  asking = true;
  $("send").disabled = true; $("send").textContent = "Writing";
  $("result").hidden = false; $("ref-col").hidden = !compare;
  out.innerHTML = $("ref").innerHTML = $("same").textContent = "";
  out.classList.add("typing");
  meta("Waiting for a free line");
  $("ref-meta").textContent = "Runs once the network has answered";
  let text = "", by = "", res = null;
  try {
    let problem = "the validator does not reply";
    await listen("api/generate", (ev, d) => {
      problem = "";
      if (ev === "chain") meta(by = `Written by ${esc(d.chain.map((w) => w.name).join(", "))}`);
      else if (ev === "token") { text += d.text; out.innerHTML = md(text); out.scrollTop = out.scrollHeight; }
      else if (ev === "failover") { notes.push(`The ${esc(d.worker)} dropped out after ${plural(d.tokens, "token")}. Another line carried on.`); meta(by); }
      else if (ev === "moved") { notes.push("The lines changed along the way. Your answer carried on."); meta(by); }
      else if (ev === "done") {
        res = d;
        out.classList.remove("typing");
        out.innerHTML = md(d.text);
        if (d.cut) notes.push("Cut here: the longest answer this network can write.");
        meta(`${by}. ${speed(d)}.`);
        if (compare) $("ref-meta").textContent = "Computing on the validator alone";
      } else if (ev === "reference") {
        $("ref").innerHTML = md(d.text); $("ref-meta").textContent = speed(d);
        if (res) $("same").textContent = sameText(res, d);
      } else if (ev === "error") problem = d.message;
    }, {prompt, max_tokens: null, compare, line: $("line").value ? $("line").value.split(",").map(Number) : null});
    if (problem) throw new Error(problem);
  } catch (err) { meta(`No answer: ${esc(err.message)}`); }
  asking = false;
  out.classList.remove("typing");
  renderLab();
});
