// What every page has: the menus, the last block of the chain, and the buttons that copy.
import {follow} from "./chain.js";

const drops = [...document.querySelectorAll(".drop > button")], open = document.querySelector(".open");
const shut = (but) => { for (const b of drops) if (b !== but) b.ariaExpanded = "false"; };
for (const b of drops) b.onclick = () => { shut(b); b.ariaExpanded = String(b.ariaExpanded !== "true"); };
open.onclick = () => { open.ariaExpanded = String(open.ariaExpanded !== "true"); };
addEventListener("click", (e) => { if (!e.target.closest(".drop")) shut(); });
addEventListener("keydown", (e) => { if (e.key === "Escape") { shut(); open.ariaExpanded = "false"; } });

// chain: {block, seconds since the pay was written}, for the pages that say more about it
follow((block, ago) => {
  const a = document.getElementById("alive"); a.hidden = false; a.querySelector("span").textContent = `block ${block.toLocaleString("en")}`;
  dispatchEvent(new CustomEvent("chain", {detail: {block, ago}}));
});

export async function copy(button, from) {
  const was = button.textContent;
  try { await navigator.clipboard.writeText(from.textContent); button.textContent = "Copied"; }
  catch { getSelection().selectAllChildren(from); button.textContent = "Selected"; }  // no right to the clipboard
  setTimeout(() => { button.textContent = was; }, 2000);
}
for (const pre of document.querySelectorAll(".code pre, .text pre")) {
  const b = document.createElement("button"); b.className = "take"; b.textContent = "Copy"; b.onclick = () => copy(b, pre.querySelector("code")); pre.append(b);
}
for (const box of document.querySelectorAll(".code")) {
  const all = [...box.querySelectorAll(".tabs button")], pres = [...box.querySelectorAll("pre")];
  all.forEach((b, i) => { b.onclick = () => all.forEach((o, j) => { o.ariaPressed = String(i === j); pres[j].hidden = i !== j; }); });
}
