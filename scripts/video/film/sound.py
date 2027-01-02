"""What is heard in the films: the voice, a beat that steps back when somebody speaks, and the sounds of what moves.

  sound.py pitch cues.json out.wav      cues.json: [[second, kind, how long, how loud], …], given by the film itself

The beats were composed by ACE Music V1 Flash (https://github.com/ACE-Music/ACE-Music-V1-Flash, outputs free of rights) and wait in .localnet/voice/. BEATS says how they are laid:
bars of a piece, one after the other, so that the drop falls on the word that it was written for. The other sounds are made here, from nothing."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

SR, AT = 48000, Path(__file__).resolve().parents[3] / ".localnet" / "voice"
RNG = np.random.default_rng(3)
BEATS = json.loads((Path(__file__).parent / "beats.json").read_text())


def band(x, low, high):
    f = np.fft.rfftfreq(len(x), 1 / SR)
    return np.fft.irfft(np.fft.rfft(x) * (1 / (1 + (low / np.maximum(f, 1)) ** 4)) * (1 / (1 + (f / high) ** 4)), len(x))


def sweep(x, lows, highs, block=2048):
    """Noise whose colour moves: overlapping blocks, each through its own band."""
    out, w = np.zeros(len(x) + block), np.hanning(block)
    for i in range(0, len(x) - block, block // 2):
        u = i / max(1, len(x) - block)
        out[i:i + block] += band(x[i:i + block] * w, lows[0] * (lows[1] / lows[0]) ** u, highs[0] * (highs[1] / highs[0]) ** u)
    return out[:len(x)]


def sound(kind, d):
    """One sound, both ears. Its instant is where it hits: for a riser or a whoosh, seconds before the end of it."""
    def t(s):
        return np.arange(int(s * SR)) / SR
    if kind == "riser":
        x, u = t(d), t(d) / d
        y = sweep(RNG.normal(size=len(x)), (200, 1800), (700, 9000)) * u ** 2.4 * .5 + np.sin(2 * np.pi * np.cumsum(55 * 2 ** (u * 2)) / SR) * u ** 3 * .12
        return np.stack([y, np.roll(y, 900)]), d
    if kind == "whoosh":
        x, u = t(d), t(d) / d
        y = sweep(RNG.normal(size=len(x)), (150, 500), (900, 3800)) * np.sin(np.pi * u ** .8) ** 2
        return np.stack([y * (1 - .6 * u), y * (.4 + .6 * u)]), d * .5
    if kind == "drop":  # the cut: a blade, then the ground
        x = t(2.6)
        boom = np.sin(2 * np.pi * np.cumsum(38 + 70 * np.exp(-x * 16)) / SR) * np.exp(-x * 1.9)
        blade = band(RNG.normal(size=len(x)), 3500, 12000) * np.exp(-x * 26) * .9 + sum(np.sin(2 * np.pi * f * x) * np.exp(-x * k) for f, k in ((2093, 5), (3136, 7), (4435, 9))) * .06
        return np.stack([boom + blade, boom + np.roll(blade, 400)]), 0
    if kind == "thud":
        x = t(.9)
        y = np.sin(2 * np.pi * np.cumsum(46 + 50 * np.exp(-x * 30)) / SR) * np.exp(-x * 6) + band(RNG.normal(size=len(x)), 120, 900) * np.exp(-x * 28) * .5
        return np.stack([y, y]), 0
    if kind == "glass":  # a slab of glass is put down
        x = t(.7)
        f = 1500 * 2 ** (RNG.integers(0, 8) / 12 * 2)
        y = sum(a * np.sin(2 * np.pi * f * m * x + m) * np.exp(-x * k) for m, a, k in ((1, 1, 14), (2.32, .5, 20), (4.25, .25, 30))) * np.minimum(1, x * 900)
        p = RNG.uniform(.3, .7)
        return np.stack([y * (1 - p), y * p]), 0
    if kind == "tick":
        x = t(.08)
        y = band(RNG.normal(size=len(x)), 1800, 7000) * np.exp(-x * 110) + np.sin(2 * np.pi * 1900 * x) * np.exp(-x * 90) * .4
        return np.stack([y, y]), 0
    if kind == "fail":
        x = t(1.1)
        y = sum(np.sign(np.sin(2 * np.pi * f * x)) for f in (73.4, 77.8, 110)) * np.exp(-x * 4)
        y = band(y, 40, 900) * .5
        return np.stack([y, y]), 0
    if kind == "yes":
        x = t(1.4)
        y = sum(np.where(x > s, np.sin(2 * np.pi * f * (x - s)) * np.exp(-(x - s) * 5) * np.minimum(1, np.maximum(0, x - s) * 400), 0) for f, s in ((659.3, 0), (987.8, .09)))
        return np.stack([y * .5, np.roll(y, 300) * .5]), 0
    raise ValueError(kind)


def beat(film, n):
    """The bars of BEATS, one after the other: [[piece, first bar, how many, second of the film], …]. Each enters on its own first beat, and the one before it leaves in 30 ms."""
    out = np.zeros((2, n + SR * 8))
    for name, bar, bars, at, *gain in BEATS[film]:
        p = BEATS["pieces"][name]
        y, sr = sf.read(AT / p["file"], dtype="float32", always_2d=True)
        assert sr == SR
        a, b = (int((p["first"] + k * p["bar"]) * SR) for k in (bar, bar + bars))
        x, i = y.T[:, max(0, a):b + int(.03 * SR)].copy(), int(at * SR)
        ramp = np.linspace(0, 1, int(.03 * SR))
        x[:, -len(ramp):] *= ramp[::-1]
        if i < 0:
            x, i = x[:, -i:], 0
        else:
            x[:, :240] *= np.linspace(0, 1, 240)
        out[:, i:i + x.shape[1]] += (x * (gain[0] if gain else 1))[:, :out.shape[1] - i]
    return out[:, :n]


def mix(film, cues, out):
    voice, sr = sf.read(AT / f"{film}.wav", dtype="float32")
    cues = json.loads(Path(cues).read_text())
    n = int(cues["seconds"] * SR)
    voice = np.pad(voice, (0, max(0, n - len(voice))))[:n]
    voice = band(voice, 65, 16000)
    # somebody speaks: the beat steps back, quickly, and returns slowly
    hop = SR // 100
    loud = np.sqrt(np.add.reduceat(voice ** 2, np.arange(0, n, hop)) / hop) > .012
    level, duck = 0.0, np.zeros(len(loud))
    for i in range(len(loud)):
        speaks = loud[i:i + 9].any()  # 90 ms ahead
        level += (speaks - level) * (.18 if speaks else .022)
        duck[i] = level
    duck = np.interp(np.arange(n), np.arange(len(duck)) * hop, duck)
    music = beat(film, n)
    mid = np.stack([band(c, 900, 4200) for c in music])  # where words live: it leaves more room there
    music = (music - mid * duck * .45) * 10 ** (-9.5 * duck / 20)
    fx = np.zeros((2, n + SR * 4))
    for at, kind, d, loudness in cues["sounds"]:
        x, before = sound(kind, d)
        i = int((at - before) * SR)
        x = x[:, max(0, -i):]
        i = max(0, i)
        fx[:, i:i + x.shape[1]] += x[:, :fx.shape[1] - i] * loudness
    all_ = voice * 1.55 + music * .5 + fx[:, :n] * (1 - .45 * duck)
    end = np.minimum(1, np.arange(n)[::-1] / (1.6 * SR))
    raw = Path(out).with_suffix(".raw.wav")
    sf.write(raw, (np.tanh(all_ * .8) / .8 * end).T, SR, subtype="FLOAT")
    # as loud as the web wants it (-14 LUFS), measured first so that nothing pumps
    m = subprocess.run(["ffmpeg", "-i", raw, "-af", "loudnorm=I=-14:TP=-1.2:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr
    m = json.loads(m[m.rindex("{"):m.rindex("}") + 1])
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-af", f"loudnorm=I=-14:TP=-1.2:LRA=11:linear=true:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}", "-ar", str(SR), out], check=True)
    raw.unlink()
    print(f"{out}: {n / SR:.1f} s, was {m['input_i']} LUFS")


if __name__ == "__main__":
    mix(*sys.argv[1:])
