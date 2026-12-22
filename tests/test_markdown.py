"""The dashboard shows the Markdown a model writes, whole or still being written, and nothing the model writes becomes a tag.

    uv run python tests/test_markdown.py     (needs node; skipped without it)
"""

import json
import shutil
import subprocess
from pathlib import Path

MD = Path(__file__).resolve().parent.parent / "blin/static/md.js"
CASES = [
    ("a **b** *c* _d_ `e*f*` ~~g~~", "<p>a <b>b</b> <i>c</i> <i>d</i> <code>e*f*</code> <s>g</s></p>"),
    ("# Title\nText\nnext", "<h5>Title</h5><p>Text<br>next</p>"),
    ("- a\n  - b\n- c", "<ul><li>a<ul><li>b</li></ul></li><li>c</li></ul>"),
    ("1. a\n\n2. b", "<ol><li>a</li><li>b</li></ol>"),
    ("1. a\n   - b\n2. c", "<ol><li>a<ul><li>b</li></ul></li><li>c</li></ol>"),
    ("|A|B|\n|-|:-:|\n|1|**2**|", "<table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td><b>2</b></td></tr></table>"),
    ("> said\n\n---", "<blockquote>said</blockquote><hr>"),
    ("```py\nx = a * b * c\n\n# no title", "<pre>x = a * b * c\n\n# no title</pre>"),  # the block is not closed yet
    ("3 * 4 * 5 and snake_case_name", "<p>3 * 4 * 5 and snake_case_name</p>"),
    ("so **bold", "<p>so bold</p>"),
    ("[ok](https://a.b/c) [no](javascript:alert(1))",
     '<p><a href="https://a.b/c" target="_blank" rel="noopener noreferrer">ok</a> [no](javascript:alert(1))</p>'),
    ("<img src=x onerror=alert(1)> `<b>`", "<p>&lt;img src=x onerror=alert(1)&gt; <code>&lt;b&gt;</code></p>"),
    ('[x](https://a"onclick="b)', '<p><a href="https://a&quot;onclick=&quot;b" target="_blank" rel="noopener noreferrer">x</a></p>'),
    ("", ""),
]

if not shutil.which("node"):
    raise SystemExit("skipped: node is not installed")
# every beginning of every text too: an answer is drawn again at each word, and must never hang or throw
js = f"const {{md}} = require({json.dumps(str(MD))}); const t = {json.dumps([c for c, _ in CASES])};" \
     "for (const x of t) for (let i = 0; i < x.length; i++) md(x.slice(0, i)); console.log(JSON.stringify(t.map(md)))"
for (text, want), got in zip(CASES, json.loads(subprocess.check_output(["node", "-e", js], timeout=20))):
    assert got == want, f"{text!r}\n  got  {got}\n  want {want}"
print("ok")
