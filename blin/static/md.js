// The Markdown that a model writes, as HTML. The text is escaped first: nothing of it can become a tag. Works on a text that
// is still being written: an open code block or an unfinished table is shown as far as it goes.
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));

function inline(text) {
  const code = [];  // what is in `code` is not Markdown
  return text.replace(/\0/g, "").replace(/(`+)([^\n]+?)\1(?!`)/g, (_, q, c) => `\0${code.push(c.trim()) - 1}\0`)
    .replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
    .replace(/\*\*\*(\S(?:.*?\S)?)\*\*\*/g, "<b><i>$1</i></b>")
    .replace(/\*\*(\S(?:.*?\S)?)\*\*/g, "<b>$1</b>")
    .replace(/(^|[^*\w])\*([^\s*](?:[^*]*?[^\s*])?)\*(?![*\w])/g, "$1<i>$2</i>")
    .replace(/(^|[^\w/])_([^\s_](?:[^_]*?[^\s_])?)_(?!\w)/g, "$1<i>$2</i>")
    .replace(/~~(\S(?:.*?\S)?)~~/g, "<s>$1</s>")
    .replace(/\*\*/g, "")  // bold that is not closed yet
    .replace(/\0(\d+)\0/g, (_, i) => `<code>${code[i]}</code>`);
}

function md(text) {
  const lines = esc(text).split("\n"), out = [];
  const item = /^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$/, rule = /^\s*([-*_])(\s*\1){2,}\s*$/, fence = /^\s*(```+|~~~+)/, head = /^\s{0,3}(#{1,6})\s+(.*?)\s*#*$/;
  const split = /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/, cells = (l) => l.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => inline(c.trim()));
  const table = (i) => lines[i].includes("|") && i + 1 < lines.length && lines[i + 1].includes("-") && lines[i + 1].includes("|") && split.test(lines[i + 1]);
  const starts = (i) => item.test(lines[i]) || rule.test(lines[i]) || fence.test(lines[i]) || head.test(lines[i]) || /^\s*&gt;/.test(lines[i]) || table(i);
  for (let i = 0; i < lines.length;) {
    const l = lines[i];
    let m;
    if (!l.trim()) i++;
    else if ((m = l.match(fence))) {
      const code = [];
      for (i++; i < lines.length && !lines[i].trim().startsWith(m[1]); i++) code.push(lines[i]);
      i++;
      out.push(`<pre>${code.join("\n")}</pre>`);
    } else if ((m = l.match(head))) { out.push(`<h5>${inline(m[2])}</h5>`); i++; }
    else if (rule.test(l)) { out.push("<hr>"); i++; }
    else if (/^\s*&gt;/.test(l)) {
      const said = [];
      for (; i < lines.length && /^\s*&gt;/.test(lines[i]); i++) said.push(inline(lines[i].replace(/^\s*&gt;\s?/, "")));
      out.push(`<blockquote>${said.join("<br>")}</blockquote>`);
    } else if (table(i)) {
      const row = (r, tag) => `<tr>${r.map((c) => `<${tag}>${c}</${tag}>`).join("")}</tr>`, rows = [row(cells(l), "th")];
      for (i += 2; i < lines.length && lines[i].includes("|"); i++) rows.push(row(cells(lines[i]), "td"));
      out.push(`<table>${rows.join("")}</table>`);
    } else if (item.test(l)) {
      const open = [];  // the lists we are in: {indent, tag}
      let list = "";
      for (; i < lines.length; i++) {
        if ((m = lines[i].match(item)) && !rule.test(lines[i])) {
          const indent = m[1].replace(/\t/g, "    ").length, number = parseInt(m[2]), tag = number >= 0 ? "ol" : "ul";
          while (open.length > 1 && indent < open.at(-1).indent) list += `</li></${open.pop().tag}>`;
          if (!open.length || indent > open.at(-1).indent + 1) { open.push({indent, tag}); list += `<${tag}${number > 1 ? ` start="${number}"` : ""}>`; }
          else if (tag !== open.at(-1).tag) { list += `</li></${open.pop().tag}><${tag}${number > 1 ? ` start="${number}"` : ""}>`; open.push({indent, tag}); }
          else list += "</li>";
          list += `<li>${inline(m[3])}`;
        } else if (lines[i].trim() && /^\s{2,}/.test(lines[i]) && !fence.test(lines[i])) list += `<br>${inline(lines[i].trim())}`;
        else if (lines[i].trim() || !(i + 1 < lines.length && (item.test(lines[i + 1]) || /^\s{2,}\S/.test(lines[i + 1])))) break;
      }
      while (open.length) list += `</li></${open.pop().tag}>`;
      out.push(list);
    } else {
      const p = [inline(l.trim())];
      for (i++; i < lines.length && lines[i].trim() && !starts(i); i++) p.push(inline(lines[i].trim()));
      out.push(`<p>${p.join("<br>")}</p>`);
    }
  }
  return out.join("");
}

if (typeof module !== "undefined") module.exports = {md};  // for tests/test_markdown.py
