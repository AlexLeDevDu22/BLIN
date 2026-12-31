"""Which of the open models that people use can BLIN serve? Asks Hugging Face for the most downloaded ones that write text, and looks for the
architecture of each among those that tests/test_architectures.py cuts without changing a bit. Writes docs/MODELS.md.

    uv run python tests/test_architectures.py > /tmp/cut.log && uv run python scripts/models.py /tmp/cut.log    # 1 min, downloads no model
"""
import ast
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LLAMA = ROOT / "vendor" / "llama.cpp"
sys.path.insert(0, str(LLAMA / "gguf-py"))
import gguf  # noqa: E402

MANY = 300
KINDS = "text-generation", "image-text-to-text"  # most of the new ones also look at pictures: BLIN serves their text
PHONES = re.compile(r"E[24]B", re.I)  # the small models of Gemma: every layer reads the others

FAMILIES = {  # architecture in the engine -> how people call it, who makes it
    "qwen4exp": ("Qwen 4, Qwen 3.8", "Alibaba"), "qwen35": ("Qwen 3.5 to 3.8, dense", "Alibaba"), "qwen35moe": ("Qwen 3.5, mixture of experts", "Alibaba"),
    "qwen3": ("Qwen 3", "Alibaba"), "qwen3moe": ("Qwen 3, mixture of experts", "Alibaba"), "qwen3vl": ("Qwen 3 VL (text)", "Alibaba"),
    "qwen2": ("Qwen 2 and 2.5, DeepSeek R1 Distill", "Alibaba, DeepSeek"), "qwen2vl": ("Qwen 2.5 VL (text)", "Alibaba"),
    "deepseek41": ("DeepSeek V4.1", "DeepSeek"), "deepseek4": ("DeepSeek V4", "DeepSeek"), "deepseek32": ("DeepSeek V3.2", "DeepSeek"),
    "deepseek2": ("DeepSeek V2, V3 and R1", "DeepSeek"), "kimi-k31": ("Kimi K3.1", "Moonshot AI"), "kimi-k3": ("Kimi K3", "Moonshot AI"),
    "glm-dsa": ("GLM 5.2 and 5.3", "Z.ai"), "glm5-next": ("GLM 5.3 Flash", "Z.ai"), "gemma4": ("Gemma 4 (26B, 31B)", "Google"),
    "gemma3": ("Gemma 3", "Google"), "gemma2": ("Gemma 2", "Google"), "gpt-oss": ("gpt-oss", "OpenAI"), "llama": ("Llama 2 and 3, Mistral, Yi", "Meta, Mistral AI, 01.AI"),
    "llama4": ("Llama 4", "Meta"), "mistral-large4": ("Mistral Large 4", "Mistral AI"), "nemochonk": ("Mistral 5", "Mistral AI"), "ergo": ("Ergo", "Amazon"), "muse-glimmer": ("Muse Glimmer", "Meta"),
    "nemotron_h": ("Nemotron 3", "NVIDIA"), "phi3": ("Phi 3 and 4", "Microsoft"), "lfm2moe": ("LFM 2.5, mixture of experts", "Liquid AI"), "lfm2": ("LFM 2.5", "Liquid AI"),
    "gpt2": ("GPT-2", "OpenAI"), "bloom": ("BLOOM", "BigScience"), "minimax-m3": ("MiniMax M3", "MiniMax"), "minimax-m2": ("MiniMax M2", "MiniMax")}
PAGE = """# The models that BLIN serves

**{yes} of the {many} most downloaded open models that write text have an architecture that BLIN cuts: {share:.0%} of their downloads.**

## The models of the subnet

Each one wakes up by itself, by the vote of the validators, as soon as the machines present can hold 1.3 times what a line of it takes: first those that users ask for, then the largest.
Machines do not choose: they join, and the network gives them layers. What each one takes is read in its published file (`scripts/catalogue.py`):

| Model | Parameters | Layers | A line takes | It wakes up with | A machine lends at least |
|---|---:|---:|---:|---:|---:|
| Kimi K3.1 Pro | 2.78 trillion | 93 | 679 GiB | 883 GiB | 12.0 GiB |
| DeepSeek V4 Pro | 1.6 trillion | 61 | 801 GiB | 1,042 GiB | 44.5 GiB |
| GLM 5.3 | 753 billion | 78 | 438 GiB | 570 GiB | 32.4 GiB |
| DeepSeek V4.1 Flash | 748 billion | 40 | 282 GiB | 366 GiB | 45.0 GiB |
| Qwen3.5 397B | 397 billion | 60 | 232 GiB | 302 GiB | 5.5 GiB |
| DeepSeek V4 Flash | 291 billion | 43 | 150 GiB | 194 GiB | 13.2 GiB |
| gpt-oss 120B | 117 billion | 36 | 60 GiB | 79 GiB | 2.7 GiB |
| Qwen3.5 35B | 35 billion | 40 | 22 GiB | 29 GiB | 1.4 GiB |
| Qwen3.5 0.8B | 0.8 billion | 24 | under 1 GiB | always awake | 0.3 GiB |

## Almost any other

Counted on {day} by `scripts/models.py`, from the public list of [Hugging Face](https://huggingface.co/models?pipeline_tag=text-generation&sort=downloads)
(text generation, and text with images, of which BLIN serves the text; downloads of 30 days).

BLIN has no list of models. The engine reads the graph of a model and finds by itself where it can be cut and what must travel, so a new model works once
llama.cpp, which computes the layers, knows it. To serve one, a validator names its file, and each machine downloads only its own layers:

```sh
python -m blin.validator --model owner/repository/file.gguf
```

| Family | Made by | Among the {many} | Downloads | Largest, parameters |
|---|---|---:|---:|---:|
{rows}

The largest open models are in [GIANTS.md](GIANTS.md): Kimi K3.1 Pro (2.78 trillion parameters), DeepSeek V4 Pro (1.6 trillion), GLM 5.3, DeepSeek V4.1 Flash.

**{n} more architectures** are cut the same way: {others}.

## How they were checked

- **Checked:** for each of these {cut} architectures, a tiny model with the exact structure and random weights, cut everywhere it can be, answers the same as in one piece, to the
  last bit (`tests/test_architectures.py`, 40 s). The largest ones also go through the router and the audits.
- **What it takes:** a file in the GGUF format. The makers or the community publish one for most models. Copies in other formats (MLX, NVFP4) are counted here with their architecture.
- **The {no} others:** models whose page gives no architecture, those that came out after our version of llama.cpp, models that do not write word after word, and the two small Gemma 4
  made for phones, whose layers all read one another and which one phone holds anyway. The most frequent: {left}.
"""


def written() -> dict[str, str]:
    """Name of an architecture on Hugging Face -> its name in the engine: what llama.cpp's converter says of each."""
    classes = {}
    for f in [LLAMA / "convert_hf_to_gguf.py", *(LLAMA / "conversion").glob("*.py")]:
        for c in ast.walk(ast.parse(f.read_text())):
            if isinstance(c, ast.ClassDef):
                arch = next((b.value.attr for b in c.body if isinstance(b, ast.Assign) and getattr(b.targets[0], "id", "") == "model_arch"
                             and isinstance(b.value, ast.Attribute)), None)
                names = [a.value for d in c.decorator_list if isinstance(d, ast.Call) and getattr(d.func, "attr", "") == "register" for a in d.args if isinstance(a, ast.Constant)]
                classes[c.name] = arch, names, [getattr(b, "id", getattr(b, "attr", "")) for b in c.bases]

    def arch_of(name):
        arch, _, bases = classes.get(name, (None, [], []))
        return arch or next((a for b in bases if (a := arch_of(b))), None)
    return {n: gguf.MODEL_ARCH_NAMES[gguf.MODEL_ARCH[arch]] for c, (_, names, _) in classes.items() if (arch := arch_of(c)) and arch != "MMPROJ" for n in names}


def popular() -> list[dict]:
    """The most downloaded models of the last 30 days, both kinds together."""
    found = {}
    for kind in KINDS:
        url = f"https://huggingface.co/api/models?pipeline_tag={kind}&sort=downloads&direction=-1&limit={MANY}" + "".join(
            f"&expand[]={x}" for x in ("config", "gguf", "downloads", "safetensors"))
        found |= {m["id"]: m for m in json.loads(subprocess.run(["curl", "-sfg", url], check=True, capture_output=True).stdout)}
    return sorted(found.values(), key=lambda m: -m["downloads"])[:MANY]


def main(log: str):
    cut = defaultdict(set)
    for line in Path(log).read_text().splitlines():
        if (m := re.match(r"(same|uncut|refused|WRONG)\s+(\S+)-(dense|moe)\s", line)):
            cut[m[2]].add(m[1])
    names, groups, missing = written(), defaultdict(list), Counter()
    models = popular()
    for m in models:
        c = m.get("config") or {}
        said = (c.get("architectures") or [""])[0]
        arch = (m.get("gguf") or {}).get("architecture") or names.get(said) or names.get(said.replace("ForConditionalGeneration", "ForCausalLM"))
        if "same" in cut.get(arch, ()) and not (arch == "gemma4" and PHONES.search(m["id"])):
            groups[arch].append(m)
        else:
            missing[arch or said or "no architecture given"] += 1
    yes = sum(map(len, groups.values()))
    share = sum(m["downloads"] for g in groups.values() for m in g) / sum(m["downloads"] for m in models)
    size = lambda m: (m.get("gguf") or m.get("safetensors") or {}).get("total") or 0
    rows = []
    for arch, g in sorted(groups.items(), key=lambda x: -sum(m["downloads"] for m in x[1])):
        if arch in FAMILIES:
            name, by = FAMILIES[arch]
            rows.append(f"| {name} | {by} | {len(g)} | {sum(m['downloads'] for m in g) / 1e6:.1f} million | {max(map(size, g)) / 1e9:,.0f} billion |".replace("| 0 billion |", "| |"))
    others = sorted(a for a in cut if "same" in cut[a] and a not in FAMILIES)
    left = ", ".join(f"{a} ({n})" for a, n in missing.most_common(5))
    (ROOT / "docs" / "MODELS.md").write_text(PAGE.format(
        yes=yes, many=len(models), share=share, day=f"{date.today():%-d %B %Y}", rows="\n".join(rows), others=", ".join(others), n=len(others),
        cut=sum("same" in x for x in cut.values()), left=left, no=len(models) - yes))
    print(f"{yes} of {len(models)} models, {share:.1%} of the downloads. Not: {dict(missing)}")

main(sys.argv[1])
