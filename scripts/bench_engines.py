"""Measure single-device decode/prefill speed of candidate engines on this machine.

Usage: python scripts/bench_engines.py torch-cpu|torch-mps|mlx [model]
Prints one JSON line so results from the Mac and the Pi can be compared.
"""
import json
import os
import platform
import resource
import sys
import time

engine = sys.argv[1]
model = sys.argv[2] if len(sys.argv) > 2 else "Qwen/Qwen3.5-0.8B"
PROMPT = ("Explain in simple words how a network of small computers can work together "
          "to run a large language model, and why that matters for accessibility. ") * 6
N_NEW = 64


def rss_gb():
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(r / (1e9 if platform.system() == "Darwin" else 1e6), 2)  # bytes on macOS, KB on Linux


out = {"engine": engine, "model": model, "host": platform.node(), "machine": platform.machine()}

if engine.startswith("torch"):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    dev = "mps" if engine == "torch-mps" else "cpu"
    dtype = torch.float16 if dev == "mps" else torch.float32
    out["dtype"] = str(dtype)
    torch.set_num_threads(os.cpu_count())
    t = time.time()
    tok = AutoTokenizer.from_pretrained(model)
    m = AutoModelForCausalLM.from_pretrained(model, dtype=dtype).to(dev).eval()
    out["load_s"] = round(time.time() - t, 1)
    ids = tok(PROMPT, return_tensors="pt").input_ids.to(dev)
    out["prompt_tokens"] = ids.shape[1]
    sync = (torch.mps.synchronize if dev == "mps" else (lambda: None))
    with torch.inference_mode():
        m.generate(ids[:, :16], max_new_tokens=4, do_sample=False)  # warm-up
        sync(); t = time.time()
        m.generate(ids, max_new_tokens=1, do_sample=False); sync()
        prefill = time.time() - t
        t = time.time()
        g = m.generate(ids, max_new_tokens=N_NEW + 1, min_new_tokens=N_NEW + 1, do_sample=False); sync()
        total = time.time() - t
    out["prefill_tok_s"] = round(ids.shape[1] / prefill, 1)
    out["decode_tok_s"] = round(N_NEW / max(total - prefill, 1e-9), 1)
    out["sample"] = tok.decode(g[0, ids.shape[1]:ids.shape[1] + 12])
elif engine == "mlx":
    import mlx.core as mx
    from mlx_lm import load, stream_generate
    out["device"] = str(mx.default_device())
    t = time.time()
    m, tok = load(model)
    out["load_s"] = round(time.time() - t, 1)
    list(stream_generate(m, tok, PROMPT[:200], max_tokens=4))  # warm-up
    last, text = None, ""
    for r in stream_generate(m, tok, PROMPT, max_tokens=N_NEW):
        last, text = r, text + r.text
    out.update(prompt_tokens=last.prompt_tokens, prefill_tok_s=round(last.prompt_tps, 1),
               decode_tok_s=round(last.generation_tps, 1), peak_mem_gb=round(last.peak_memory, 2),
               sample=text[:60])
out["max_rss_gb"] = rss_gb()
print(json.dumps(out, ensure_ascii=False))
