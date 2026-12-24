"""How good are the drafts? Runs the whole model on this machine with its own draft head (MTP), on the
prompts of the benchmark, and checks that the answers do not change.

    uv run python scripts/speculation.py                      # drafts among the 32,768 most frequent tokens
    uv run python scripts/speculation.py --vocab 0 --draft 8  # among all of them, 8 at a time

For each prompt: the chance that the 1st, 2nd... draft is right when the ones before it are, and the tokens
made per pass if every pass carried 1, 2, 3... drafts.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.engines import DRAFT_VOCAB, MODELS, LlamaCppShard, Spec, gguf_path  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="qwen3.5-0.8b", choices=list(MODELS))
    ap.add_argument("--quant", default="Q8_0")
    ap.add_argument("--draft", type=int, default=6)
    ap.add_argument("--vocab", type=int, default=DRAFT_VOCAB)
    ap.add_argument("--tokens", type=int, default=128)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--gpu-layers", type=int, default=99)
    a = ap.parse_args()

    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(MODELS[a.model]["hf"])
    prompts = json.loads((ROOT / "scripts/bench_prompts.json").read_text())
    sh = LlamaCppShard(gguf_path(a.model, a.quant), 0, -1, gpu_layers=a.gpu_layers, draft_vocab=a.vocab, n_seq=2)
    eos = {tok.eos_token_id, tok.convert_tokens_to_ids("<|endoftext|>")}
    kw = {"temperature": a.temperature, "seed": 7}
    right, tried = np.zeros(a.draft), np.zeros(a.draft)
    rows, conf, same, t_plain, t_spec = [], [], 0, 0.0, 0.0
    from blin.router import choose
    for name, prompt in prompts.items():
        text = tok.apply_chat_template([{"role": "user", "content": prompt}], tokenize=False, add_generation_prompt=True,
                                       enable_thinking=False)
        ids = np.array(tok(text)["input_ids"], np.int32)
        plain, x, pos = [], ids, 0
        t0 = time.perf_counter()
        while len(plain) < a.tokens:  # without speculation
            y = sh.forward(0, pos, x, "k")
            pos += len(x)
            t = choose(y, a.temperature, 7, pos)
            plain.append(t)
            if t in eos:
                break
            x = np.array([t], np.int32)
        t_plain += time.perf_counter() - t0
        out, x, pos, drafts, p_old, ok, n_try = [], ids, 0, [], [], np.zeros(a.draft), np.zeros(a.draft)
        t0 = time.perf_counter()
        done = False
        while not done:  # with it
            s = Spec.read(sh.forward(1, pos, x, "s", check=len(drafts), draft=a.draft, **kw))
            for i in range(len(drafts)):
                if i <= s.kept:
                    n_try[i] += 1
                    ok[i] += i < s.kept
                    conf.append((p_old[i], i < s.kept))
            base = pos + len(x) - len(drafts)
            for i in range(s.kept + 1):
                t = choose(s.topk[i], a.temperature, 7, base + i)
                assert i == s.kept or t == drafts[i]
                out.append(t)
                if t in eos or len(out) >= a.tokens:
                    done = True
                    break
            pos = base + s.kept
            drafts, p_old = list(s.drafts), s.p
            x = np.array([out[-1], *drafts], np.int32)
        t_spec += time.perf_counter() - t0
        same += out == plain
        if out != plain:
            i = next((i for i, (u, v) in enumerate(zip(out, plain)) if u != v), min(len(out), len(plain)))
            print(f"   {name}: the answers differ from token {i}")
        right += ok
        tried += n_try
        rows.append((name, len(out), ok, n_try))
    rate = lambda o, n: np.divide(o, n, out=np.zeros(len(o)), where=n > 0)
    per_pass = lambda o, n: 1 + np.cumsum(np.cumprod(rate(o, n)))
    print(f"\n{a.model} {a.quant}, drafts among {a.vocab or sh.n_vocab} tokens, temperature {a.temperature}")
    print(f"{'prompt':>10}  chance that draft 1, 2... is right" + " " * max(0, 5 * a.draft - 22) + "tokens per pass with 1, 2... drafts")
    for name, _, o, n in [*rows, ("all", 0, right, tried)]:
        print(f"{name:>10}  " + " ".join(f"{v:4.0%}" for v in rate(o, n)) + "    " + " ".join(f"{v:4.2f}" for v in per_pass(o, n)))
    conf = np.array(conf)
    print("\na draft's own probability against how often it is right:")
    for lo, hi in zip((0, .2, .4, .6, .8, .95), (.2, .4, .6, .8, .95, 1.01)):
        m = (conf[:, 0] >= lo) & (conf[:, 0] < hi)
        if m.any():
            print(f"  {lo:.2f}-{min(hi, 1):.2f}: {conf[m, 1].mean():4.0%} of {m.sum()}")
    print(f"\nsame answer on {same} of {len(rows)} prompts; {t_plain:.1f} s without speculation, {t_spec:.1f} s with")
    sh.close()


if __name__ == "__main__":
    main()
