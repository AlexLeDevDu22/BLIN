"""The words of a model come from its own file: the same numbers and the same conversations as the tokenizer its makers publish, for
Qwen3.5-0.8B. What transformers gives is kept here; with it installed (uv sync --extra reference), other texts are compared too.

    uv run python tests/test_words.py
"""

import random
import sys
from hashlib import blake2b
from importlib.util import find_spec
from pathlib import Path
from unicodedata import ucd_3_2_0

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.words import words  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
short = lambda ids: blake2b(repr(ids).encode(), digest_size=8).hexdigest()
TEXTS = {"Hello world": "9ef80120f8616a53", "  deux espaces\n\n\ttab é à ü 你好 🙂🧑‍🚀": "d9967a024a864fc9", "<|im_start|>user\nhi<|im_end|>\n<think>\n\n</think>": "e85432c0249d00c8",
         "a\x00b": "9663a1b54d83b7cc", "e\u0301te\u0301": "1f232caa55cba3df", "": "71857576257465c7"}
FIRST = [{"role": "system", "content": "Be kind."}, {"role": "user", "content": 'Hi <b> "x"'}]
AGAIN = [{"role": "user", "content": "again"}]

w = words("qwen3.5-0.8b", "Q8_0")
for text, want in TEXTS.items():
    ids = w.encode(text)
    assert short(ids) == want, (text, ids, short(ids))
first, again = w.chat(FIRST), w.chat(AGAIN, more=True)
assert first == '<|im_start|>system\nBe kind.<|im_end|>\n<|im_start|>user\nHi <b> "x"<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n', first
assert again == "<|im_end|>\n<|im_start|>user\nagain<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n", again
assert w.close == "<|im_end|>" and w.encode(w.close)[0] in w.ends
# text goes on from what was read: the numbers of the whole are those of the parts, where a mark of the conversation cuts it
assert w.encode(first + "Hello") + w.encode(again, start=False) == w.encode(first + "Hello" + again)

if find_spec("transformers"):
    from transformers import AutoTokenizer
    theirs, rng = AutoTokenizer.from_pretrained("Qwen/Qwen3.5-0.8B"), random.Random(1)
    many = [(ROOT / p).read_text() for p in ("README.md", "blin/router.py", "docs/ROADMAP.md")]
    old = [c for c in map(chr, range(32, 0x3000)) if ucd_3_2_0.category(c) != "Cn"]  # in the tables of both, whatever their age
    many += ["".join(rng.choices(old, k=300)) for _ in range(50)]
    for text in [*TEXTS, *many]:
        ids = theirs(text)["input_ids"]
        assert w.encode(text) == ids and w.decode(ids) == theirs.decode(ids), text[:80]
    chat = lambda m: theirs.apply_chat_template(m, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    assert first == chat(FIRST) and again == theirs.eos_token + "\n" + chat(AGAIN)
    print(f"ok    the same as transformers on {len(TEXTS) + len(many)} texts")
print("ok    the words of the model, from its file")
