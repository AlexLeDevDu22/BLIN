// The pages of the site: each part runs only where its element is.
import {copy} from "./nav.js";

const $ = (id) => document.getElementById(id), all = (css, from = document) => [...from.querySelectorAll(css)];

const lines = all("[data-line]");
if (lines.length) import("./line.js").then(({mount}) => lines.forEach(mount));

if (document.querySelector(".reel")) import("./film.js");
if (document.querySelector(".opening")) import("./home.js");
if ($("ask")) import("./ask.js");

for (const b of all("[data-copy]")) b.onclick = () => copy(b, $(b.dataset.copy));

// the last block of Bittensor's testnet, and when our validator last wrote the pay
addEventListener("chain", ({detail: {block, ago}}) => {
  if (!$("block")) return;
  const m = Math.round(ago / 60); $("block").textContent = block.toLocaleString("en"); $("wrote").textContent = m < 2 ? "a moment ago" : m < 120 ? `${m} minutes ago` : `${Math.round(m / 60)} hours ago`;
});

// ---- is my model in the list?
if ($("find")) {
  const rows = all("[data-find] tbody tr"), names = all("#archs span"), said = $("found");
  $("find").oninput = () => {
    const q = $("find").value.trim().toLowerCase().replace(/[^a-z0-9]/g, ""), is = (e) => !q || e.textContent.toLowerCase().replace(/[^a-z0-9]/g, "").includes(q);
    let n = 0; for (const e of [...rows, ...names]) { e.hidden = !is(e); n += !e.hidden; }
    said.textContent = !q ? "" : n ? `${n} famil${n > 1 ? "ies" : "y"} of models` : "Not in this list. If llama.cpp reads the model, BLIN very likely cuts it.";
  };
}

// ---- what an audit sees of each way to cheat
if ($("cheats")) for (const b of all("#cheats button")) b.onclick = () => {
  for (const o of all("#cheats button")) o.ariaPressed = String(o === b);
  const {off, limit, say, end} = b.dataset, x = (v) => Math.max(0, Math.min(100, (Math.log10(v) + 2) / 6 * 100));  // from 0.01 to 10,000 %
  $("needle").style.left = x(+off) + "%"; $("limit").style.left = x(+limit) + "%"; $("limit").firstElementChild.textContent = `limit ${limit}%`;
  const bad = +off > +limit; $("verdict").className = bad ? "bad" : "good"; $("verdict").innerHTML = `<b>${end}</b>${say}`; $("needle").className = bad ? "bad" : "good"; $("needle").firstElementChild.textContent = `${(+off).toLocaleString("en")}% off`;
};

// ---- the validators: tap one to make it lie, once more to stop it
if ($("council")) {
  const seats = all("#council button"), states = ["ok", "lies", "away"], words = {ok: "honest", lies: "lying", away: "stopped"};
  const show = () => {
    const sum = Object.fromEntries(states.map((s) => [s, seats.filter((b) => b.dataset.is === s).reduce((v, b) => v + +b.dataset.stake, 0)]));
    for (const s of states) $("bar-" + s).style.width = sum[s] + "%";
    const passes = sum.ok * 3 >= 200, block = sum.lies * 3 >= 200;
    $("decision").className = passes ? "good" : "bad";
    $("decision").innerHTML = passes ? `<b>The plan is valid.</b> Honest validators hold ${sum.ok}% of the stake and sign the same plan. ${sum.lies ? "The false one gets no other signature, and no machine obeys it." : sum.away ? "The answers of the others go on." : "Every machine obeys it."}`
      : block ? "<b>The liars decide.</b> They hold two thirds of all the stake of the subnet: nothing less is enough." : `<b>Nothing new is decided.</b> Neither side has two thirds. The lines go on as they were last decided, and answers continue.`;
  };
  for (const b of seats) b.onclick = () => { b.dataset.is = states[(states.indexOf(b.dataset.is) + 1) % 3]; b.querySelector("span").textContent = words[b.dataset.is]; show(); };
  $("honest").onclick = () => { for (const b of seats) { b.dataset.is = "ok"; b.querySelector("span").textContent = "honest"; } show(); };
  show();
}

// ---- the documentation, on a phone: the list of pages starts closed
const side = document.querySelector(".side"); if (side && innerWidth < 1000) side.open = false;
