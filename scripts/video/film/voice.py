"""The voice of the films. The speaker was drawn by VoxCPM2 (Apache 2.0, https://github.com/OpenBMB/VoxCPM) from a description, once; it then reads every sentence several times.

  voice.py read pitch 4 [names]   four takes of each sentence (on a Mac: mlx-audio)
  voice.py pick pitch             keeps the best take of each, puts them one after the other, and writes said/pitch.json: when each word is heard

Its own environment: uv pip install mlx-audio faster-whisper audiobox-aesthetics torchaudio librosa soundfile. The takes stay in .localnet/voice/."""
import glob
import json
import re
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from text import FILMS, HOLD, write

AT = Path(__file__).resolve().parents[3] / ".localnet" / "voice"
SPEAKER = "A British man in his forties, warm low voice, elegant and calm, premium product film narrator, studio recording"
SAID = "So, we cut the model. Each machine holds a few layers. A word travels through all of them, and the answer comes out. The demand is there. The machines are there."


def read(film, takes="4", *only):
    import mlx.core as mx
    from mlx_audio.tts.utils import load_model
    m, one, n = load_model("mlx-community/VoxCPM2-bf16"), AT / "speaker.wav", int(takes)

    def say(path, seed, **how):
        mx.random.seed(seed)
        r = list(m.generate(cfg_value=2.0, **how))
        sf.write(path, np.concatenate([np.array(x.audio) for x in r]), r[0].sample_rate, subtype="PCM_24")
        mx.clear_cache()
    if not one.exists():
        say(one, 103, text=SAID, instruct=SPEAKER, inference_timesteps=20)
    (AT / "takes").mkdir(parents=True, exist_ok=True)
    for name, _, text in FILMS[film]:
        for i in range(n):
            f = AT / "takes" / f"{film}-{name}_{i}.wav"
            if (not only or name in only) and (only or not f.exists()):
                say(f, 500 + i * 7 + len(text), text=text, ref_audio=str(one), prompt_audio=str(one), prompt_text=SAID, inference_timesteps=24)
                print(f.name, flush=True)


def spoken(text):
    return re.sub(r"[^a-z' ]", "", text.lower().replace("-", " ")).split()


def align(y, sr, text):
    """When each word of the text is heard: the letters that a speech model hears, laid on the letters that we know."""
    import torch
    import torchaudio
    from torchaudio.functional import forced_align, merge_tokens, resample
    b = torchaudio.pipelines.WAV2VEC2_ASR_BASE_960H
    align.model = getattr(align, "model", None) or b.get_model()
    letters = {c: i for i, c in enumerate(b.get_labels())}
    with torch.inference_mode():
        p = torch.log_softmax(align.model(resample(torch.from_numpy(y)[None], sr, b.sample_rate))[0], -1)
    words = text.split()
    ids = [[letters[c] for c in "|".join(spoken(w)).upper()] for w in words]
    flat = [i for k, w in enumerate(ids) for i in ([letters["|"]] if k else []) + w]
    a, s = forced_align(p, torch.tensor([flat]), blank=0)
    spans, k, out, sec = merge_tokens(a[0], s[0].exp()), 0, [], len(y) / sr / p.shape[1]
    for n, w in enumerate(ids):
        k += n > 0
        out.append([words[n], spans[k].start * sec, spans[k + len(w) - 1].end * sec])
        k += len(w)
    return out, float(np.mean([x.score for x in spans]))


def judge(files, texts):
    """What a speech model hears, and what Meta's judge of sound says of it."""
    import librosa
    import torch
    from audiobox_aesthetics.infer import initialize_predictor
    from faster_whisper import WhisperModel
    ear, taste, rows = WhisperModel("deepdml/faster-whisper-large-v3-turbo-ct2", device="cpu", compute_type="int8", cpu_threads=6), initialize_predictor(), []
    for f, text in zip(files, texts):
        y, sr = sf.read(f, dtype="float32")
        t = taste.forward([{"path": torch.from_numpy(y[None].copy()), "sample_rate": sr}])[0]
        heard = " ".join(x.text for x in ear.transcribe(librosa.resample(y, orig_sr=sr, target_sr=16000), language="en", beam_size=5)[0]).strip()
        f0 = librosa.pyin(librosa.resample(y, orig_sr=sr, target_sr=16000), fmin=60, fmax=300, sr=16000)[0]
        rows.append({"file": Path(f).name, "heard": heard, "pq": float(t["PQ"]), "ce": float(t["CE"]), "hz": float(np.nanmedian(f0)), "seconds": len(y) / sr})
        print(f"{Path(f).name:24} {rows[-1]['pq']:.2f} {rows[-1]['ce']:.2f} {rows[-1]['hz']:4.0f} Hz {rows[-1]['seconds']:5.2f} s  {heard}", flush=True)
    return rows


def pick(film, *chosen):
    """chosen: name=2 forces a take."""
    force, files = dict(c.split("=") for c in chosen), sorted(glob.glob(str(AT / "takes" / f"{film}-*.wav")))
    saved = AT / f"{film}.judged.json"
    rows = {r["file"]: r for r in json.loads(saved.read_text())} if saved.exists() else {}
    new, texts = [f for f in files if Path(f).name not in rows], {n: t for n, _, t in FILMS[film]}
    if new:
        rows |= {r["file"]: r for r in judge(new, [texts[Path(f).stem[len(film) + 1:].rsplit("_", 1)[0]] for f in new])}
        saved.write_text(json.dumps(list(rows.values()), indent=0))
    t, said, track, sr = 0.0, {}, [], 48000
    for name, before, text in FILMS[film]:
        mine = [r for k, r in rows.items() if re.fullmatch(rf"{film}-{name}_\d+\.wav", k)]
        best = max(mine, key=lambda r: r["pq"] + r["ce"] - abs(np.log2(r["hz"] / 115)) * 3 - .25 * abs(r["seconds"] - np.median([x["seconds"] for x in mine])))
        f = AT / "takes" / (f"{film}-{name}_{force[name]}.wav" if name in force else best["file"])
        y, sr = sf.read(f, dtype="float32")
        words, sure = align(y, sr, text)
        a, b = max(0, int((words[0][1] - .06) * sr)), min(len(y), int((words[-1][2] + .22) * sr))
        y = y[a:b] * np.minimum(1, np.minimum(np.arange(b - a) / (.02 * sr), np.arange(b - a)[::-1] / (.12 * sr)))
        y *= .09 / np.sqrt(np.mean(y[np.abs(y) > .01] ** 2))  # every sentence as loud as the others
        words = [[w, x - a / sr, z - a / sr] for w, x, z in words]
        for i in range(len(words) - 2, -1, -1):
            hold = HOLD[film].get((name, words[i][0]))
            if hold:
                near = int(words[i][2] * sr), int(words[i + 1][1] * sr)
                cut = near[0] + int(np.argmin(np.convolve(y[near[0]:near[1]] ** 2, np.ones(480), "same")))  # where it is quietest
                y = np.concatenate([y[:cut], np.zeros(int(hold * sr)), y[cut:]])
                words[i + 1:] = [[w, x + hold, z + hold] for w, x, z in words[i + 1:]]
        track += [np.zeros(int(before * sr), np.float32), y.astype(np.float32)]
        t += before
        said[name] = (t, [[w, t + x, t + z] for w, x, z in words])
        t += len(y) / sr
        print(f"{film} {name:8} {f.name:22} sure {sure:.2f}  {said[name][0]:6.2f} to {t:6.2f} s")
    sf.write(AT / f"{film}.wav", np.concatenate(track), sr, subtype="PCM_24")
    print(write(film, said), "s")


if __name__ == "__main__":
    {"read": read, "pick": pick}[sys.argv[1]](*sys.argv[2:])
