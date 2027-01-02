// A question to the network in service, and the receipt of its answer (blin/receipts.py). The browser of the visitor computes both digests itself.
const $ = (id) => document.getElementById(id), MODEL = "qwen3.5-0.8b";
const sha = async (text) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)))].map((b) => b.toString(16).padStart(2, "0")).join("");
// what the validator signs is written with its keys in order, and nothing but ASCII (blin/council.py, canon)
const canon = (x) => JSON.stringify(x).replace(/[\u007f-\uffff]/g, (c) => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"));
const SAYS = {waiting: "one of its layers is computed again", pass: "computed again: the same numbers", doubt: "computed again: the numbers are a little off", fail: "computed again: the numbers are wrong. Banned",
  "not shown": "did not show its work", error: "the validator could not compute it"};

/** The words as they come, then the id of the receipt. */
async function ask(messages, say) {
  const r = await fetch("/v1/chat/completions", {method: "POST", headers: {"content-type": "application/json"},
    body: JSON.stringify({model: MODEL, messages, max_tokens: 48, temperature: 0, stream: true, check: true})});
  if (!r.ok) throw Error((await r.json()).error.message);
  const from = r.body.pipeThrough(new TextDecoderStream()).getReader();
  for (let rest = "", answer = "", id; ;) {
    const {done, value} = await from.read();
    if (done) return {id, answer};
    const lines = (rest + value).split("\n"); rest = lines.pop();
    for (const l of lines.filter((l) => l.startsWith("data: {"))) {
      const d = JSON.parse(l.slice(6));
      if (d.error) throw Error(d.error.message);
      id = d.id; say(answer += d.choices[0]?.delta.content ?? "");
    }
  }
}

function draw(r, mine) {
  const machines = r.machines.toSorted((a, b) => a.layers[0] - b.layers[0]), checked = new Set(machines.flatMap(({check: c}) => c?.verdict === "pass" ? Array.from({length: c.layers[1] - c.layers[0]}, (_, i) => c.layers[0] + i) : []));
  $("strip").replaceChildren(...machines.flatMap(({layers: [a, b]}, m) => Array.from({length: b - a}, (_, i) => Object.assign(document.createElement("i"), {className: checked.has(a + i) ? "on" : `m${m % 2}`}))));
  $("crew").replaceChildren(...machines.map(({uid, layers: [a, b], check: c}) => {
    const li = document.createElement("li"), who = document.createElement("b"), what = document.createElement("span");
    who.textContent = `Machine ${uid}, layers ${a + 1} to ${b}`; li.className = {pass: "good", fail: "bad"}[c?.verdict] ?? ""; li.append(who, what);
    what.textContent = c?.layers ? `Layer ${c.layers[0] + 1} ${SAYS[c.verdict]}` : `Now ${SAYS[c?.verdict ?? "waiting"]}`;
    return li;
  }));
  const same = mine[0] === r.question_sha256 && mine[1] === r.answer_sha256;
  $("file").textContent = r.weights.split("/").pop(); $("file").href = r.weights; $("sum").textContent = `SHA-256 ${r.weights_sha256[0].slice(0, 16)}`;
  $("digests").textContent = same ? "Your browser computed their digests: they are those of the receipt" : "Their digests are NOT those of the receipt"; $("digests").className = same ? "" : "bad";
  $("signer").textContent = `${r.validator.slice(0, 8)}, validator of subnet ${r.netuid}, at block ${r.block.toLocaleString("en")}`;
  $("whole").href = `/v1/receipts/${r.id}`; $("receipt").classList.remove("empty");
}

const wait = (ms) => new Promise((ok) => setTimeout(ok, ms));
$("asking").onsubmit = async (e) => {
  e.preventDefault();
  const go = $("asking").querySelector("button"), messages = [{content: $("question").value.trim(), role: "user"}];
  if (!messages[0].content) return $("question").focus();
  go.disabled = true; $("receipt").classList.add("empty"); for (const i of $("strip").querySelectorAll(".on")) i.className = "m0"; $("said").className = ""; $("said").textContent = "The machines read your question";
  try {
    const {id, answer} = await ask(messages, (text) => { if (text) { $("said").className = "says"; $("said").textContent = text.replaceAll("**", ""); } });
    const mine = [await sha(canon(messages)), await sha(answer)];
    for (let n = 0, r; n < 120 && r?.status !== "checked"; n++) {
      if (r) await wait(700);
      const x = await fetch(`/v1/receipts/${id}`); if (!x.ok) throw Error("the receipt is not there any more");
      draw(r = await x.json(), mine);
    }
  } catch (e) { $("said").className = "bad"; $("said").textContent = `It stopped: ${e.message}`; }
  go.disabled = false;
};
// a validator that gives no receipts: the page does without this part
fetch("/v1/service.json").then((r) => { $("ask").hidden = !r.ok; }).catch(() => {});
