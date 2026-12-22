"""The soundtrack of the film, synthesised here from nothing: no sample, no licence.

120 beats a minute, A minor: warm analog pads, a deep bass, a soft kick that makes them breathe, short plucks in a long
echo. build.py gives it the scenes and the cues of film.js (what lands when); SCORE says what plays in each scene.
"""
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

SR, BEAT, BAR = 48000, 0.5, 2.0
RNG = np.random.default_rng(7)
A = [(45, 60, 64, 67, 71), (41, 57, 60, 64, 67), (48, 59, 62, 64, 67), (43, 59, 62, 66, 69)]  # Am9 Fmaj9 Cmaj9 Gmaj9
B = [(38, 57, 60, 64, 65), (45, 59, 60, 64, 67), (41, 57, 60, 64, 67), (40, 59, 62, 64, 67)]  # Dm9 Am9 Fmaj9 Em7
D = [(45, 57, 60, 64), (45, 57, 60, 65), (41, 56, 60, 65), (40, 56, 59, 64)]  # darker
# scene: chords, brightness of the pad (Hz), then (from, to, instruments) in seconds of the scene
SCORE = {
    "hook": (D, 700, [(0, 6, "pad pulse"), (6, 9.5, "pad pulse hat")]),
    "title": (A, 2200, [(0, 6, "pad bass kick clap hat pluck")]),
    "pipeline": (A, 1300, [(0, 6, "pad bass pluck"), (6, 14, "pad bass kick hat"), (14, 18, "pad bass kick clap hat pluck")]),
    "planner": (B, 1400, [(0, 6, "pad bass kick hat"), (6, 14, "pad bass kick clap hat pluck2")]),
    "failover": (D, 700, [(0, 2.5, "pad bass kick hat"), (2.5, 6.5, "pad pulse"), (6.5, 14, "pad bass kick clap hat")]),
    "cheat": (D, 900, [(0, 6, "pad pulse kick"), (7.5, 14, "pad bass kick clap hat")]),
    "scale": (B, 1500, [(0, 4, "pad"), (4, 12, "pad bass kick hat pluck2"), (13.5, 22, "pad bass kick clap hat pluck")]),
    "apps": (A, 1800, [(0, 7.5, "pad bass kick hat"), (8.3, 22, "pad bass kick clap hat pluck2")]),
    "results": (B, 1500, [(0, 10, "pad bass kick clap hat")]),
    "race": (D, 1300, [(0, 14, "pad bass kick hat pluck2")]),
    "speed": (A, 1500, [(0, 8, "pad bass kick hat"), (8, 14.5, "pad bass kick clap hat pluck"), (16, 22, "pad bass kick clap hat pluck2")]),
    "models": (B, 1100, [(0, 12, "pad bass pluck")]),
    "economy": (B, 1000, [(0, 9.7, "pad bass kick hat"), (10, 17.6, "pad bass kick hat pluck2"), (18, 21.5, "pad pulse"), (21.5, 26, "pad bass kick hat")]),
    "chutes": (A, 1200, [(0, 14, "pad bass kick clap hat")]),
    "uses": (B, 1700, [(0, 10.5, "pad bass kick clap hat pluck")]),
    "close": (A, 2200, [(0, 2.8, "pad"), (4, 11, "pad bass kick clap hat pluck"), (11, 14, "pad")]),
}
PLUCK = {"pluck": [(0, 1), (3, 3), (6, 2), (10, 4), (13, 3)], "pluck2": [(2, 4), (5, 2), (8, 3), (14, 1)]}  # (sixteenth, note of the chord)


def hz(note):
    return 440 * 2 ** ((note - 69) / 12)


def time_of(seconds):
    return np.arange(int(seconds * SR)) / SR


def fade(x, a=0.005, r=0.02):
    n, m = max(int(a * SR), 1), max(int(r * SR), 1)
    x[..., :n] *= np.linspace(0, 1, n)
    x[..., -m:] *= np.linspace(1, 0, m)
    return x


def band(x, low, high):
    """Keeps the frequencies between low and high, with soft shoulders."""
    f = np.fft.rfftfreq(x.shape[-1], 1 / SR)
    return np.fft.irfft(np.fft.rfft(x) / (1 + (low / np.maximum(f, 1)) ** 4) / (1 + (f / high) ** 4), x.shape[-1])


@lru_cache(None)
def saw(note, seconds, cut, seed=0):
    """A warm saw: its harmonics fade above `cut`. Two of them, slightly apart, on each side."""
    t, out = time_of(seconds), np.zeros((2, int(seconds * SR)))
    rng = np.random.default_rng(note * 31 + seed)
    for side in range(2):
        for cents in (-7, 5):
            f = hz(note) * 2 ** ((cents + side * 3) / 1200)
            for n in range(1, int(min(40, 9000 / f)) + 1):
                out[side] += np.sin(2 * np.pi * f * n * t + rng.uniform(0, 6.28)) / n / (1 + (f * n / cut) ** 2)
    return out


@lru_cache(None)
def pluck(note):
    t, f = time_of(0.9), hz(note)
    x = sum(np.sin(2 * np.pi * f * n * t) * a * np.exp(-t * d) for n, a, d in ((1, 1, 6), (2, .35, 11), (3, .16, 18), (5, .05, 30)))
    return fade(x, 0.003, 0.05)


@lru_cache(None)
def bass(note):
    t, f = time_of(0.24), hz(note)
    x = np.tanh(1.8 * (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) + 0.12 * np.sin(6 * np.pi * f * t)))
    return fade(x * np.exp(-t * 3), 0.006, 0.05)


@lru_cache(None)
def drum(kind):
    rng = np.random.default_rng(3)
    if kind == "kick":
        t = time_of(0.34)
        return fade(np.tanh(1.7 * np.sin(2 * np.pi * (47 * t + 105 / 34 * (1 - np.exp(-34 * t)))) * np.exp(-t * 9)) + 0.05 * band(rng.normal(size=len(t)), 2000, 7000) * np.exp(-t * 200), 0.001)
    if kind == "clap":
        t = time_of(0.26)
        return fade(band(rng.normal(size=len(t)), 900, 5200) * (np.exp(-t * 26) + 0.6 * np.exp(-np.abs(t - 0.012) * 300)), 0.001)
    t = time_of(0.07)
    return fade(band(rng.normal(size=len(t)), 6500, 12000) * np.exp(-t * 70), 0.001)


def cue_sound(kind, v):
    """A sound and how long before the cue it starts."""
    if kind == "tick":
        t = time_of(0.18)
        return 0.16 * v * (np.sin(2 * np.pi * 1320 * t) + 0.4 * np.sin(2 * np.pi * 1980 * t)) * np.exp(-t * 38), 0
    if kind == "hit":
        t = time_of(1.1)
        return v * (0.55 * np.sin(2 * np.pi * (44 * t + 2.6 * (1 - np.exp(-22 * t)))) * np.exp(-t * 4) + 0.12 * band(RNG.normal(size=len(t)), 200, 3000) * np.exp(-t * 13)), 0
    if kind == "drop":
        t = time_of(2.8)
        return 0.8 * np.sin(2 * np.pi * (38 * t + 4 * (1 - np.exp(-16 * t)))) * np.exp(-t * 1.9) + 0.22 * band(RNG.normal(size=len(t)), 900, 9000) * np.exp(-t * 2.4), 0
    if kind == "whoosh":
        t = time_of(0.9)
        x = RNG.normal(size=len(t))
        k = np.clip(t / 0.45, 0, 1)
        return 0.2 * (band(x, 200, 900) * (1 - k) * 1.5 + band(x, 700, 4200) * k) * np.sin(np.pi * np.clip(t / 0.9, 0, 1)) ** 2, 0.2
    if kind == "riser":
        t = time_of(v)
        k = t / v
        return 0.17 * k ** 2.2 * (band(RNG.normal(size=len(t)), 600, 2600) * (1 - k) + band(RNG.normal(size=len(t)), 2200, 9000) * k + 0.35 * np.sin(2 * np.pi * (110 * t + 110 * t * k))), 0
    if kind == "fail":
        t = time_of(1.8)
        return 0.6 * np.tanh(2 * (np.sin(2 * np.pi * (75 * t - 11 * t * t)) + 0.5 * np.sin(2 * np.pi * (79.5 * t - 11 * t * t)))) * np.exp(-t * 2.6), 0
    if kind == "end":
        t = time_of(3)
        return 0.3 * sum(np.sin(2 * np.pi * hz(n) * t) for n in (33, 57, 64, 71, 72)) / 3 * np.exp(-t * 1.3), 0
    raise KeyError(kind)


def compose(scenes, cues, seconds, out: Path):
    size = int((seconds + 4) * SR)
    dry, pads, wet = np.zeros((2, size)), np.zeros((2, size)), np.zeros((2, size))

    def put(track, x, at, gain=1.0, pan=0.0):
        i = int(at * SR)
        x = np.atleast_2d(x)[:, :max(0, size - i)] if i >= 0 else np.atleast_2d(x)[:, -i:]
        i = max(i, 0)
        track[0, i:i + x.shape[1]] += gain * (1 - max(pan, 0)) * x[0]
        track[1, i:i + x.shape[1]] += gain * (1 + min(pan, 0)) * x[-1]

    kicks = []
    for s in scenes:
        chords, bright, parts = SCORE[s["id"]]
        for a, b, what in parts:
            what = what.split()
            for step in range(int(np.ceil(a * 8 - 1e-6)), int(b * 8)):  # sixteenths
                at, k, chord = s["at"] + step / 8, step % 16, chords[step // 16 % 4]
                if "pad" in what and (k == 0 or step == int(np.ceil(a * 8 - 1e-6))):
                    d = min((16 - k) / 8, b - step / 8)
                    for n in chord[1:]:
                        put(pads, fade(saw(n, 2.0, bright)[:, :int(d * SR)].copy(), 0.06, min(0.12, d / 3)), at, 0.075)
                    put(pads, fade(saw(chord[0], 2.0, 320)[:, :int(d * SR)].copy(), 0.03, min(0.1, d / 3)), at, 0.10)
                if "bass" in what and k in (0, 3, 6, 8, 11, 14):
                    put(dry, bass(chord[0] - (12 if chord[0] > 40 else 0) + (12 if k == 14 else 0)), at, 0.30)
                if "pulse" in what and k % 2 == 0:
                    put(dry, bass(chord[0] - 12), at, 0.26 if k % 8 == 0 else 0.13)
                if "kick" in what and k % 4 == 0:
                    put(dry, drum("kick"), at, 0.62)
                    kicks.append(at)
                if "clap" in what and k % 8 == 4:
                    put(dry, drum("clap"), at, 0.28)
                    put(wet, drum("clap"), at, 0.16)
                if "hat" in what and k % 4 != 0:
                    put(dry, drum("hat"), at, 0.17 if k % 4 == 2 else 0.06, 0.25 if k % 8 > 4 else -0.25)
                for name, notes in PLUCK.items():
                    for at16, note in notes if name in what else ():
                        if at16 == k:
                            x = pluck(chord[note % len(chord)] + (12 if step // 32 % 2 else 0))
                            put(dry, x, at, 0.10)
                            put(wet, x, at, 0.12)
                            for e in range(1, 4):  # an echo from side to side, three sixteenths apart
                                put(wet, x, at + e * 0.375, 0.09 * 0.55 ** e, 0.7 if e % 2 else -0.7)
    duck, t = np.ones(size), time_of(0.36)
    dip = 1 - 0.62 * np.exp(-t * 9) * (1 - t / 0.36)
    for at in kicks:
        i = int(at * SR)
        duck[i:i + len(dip)] = np.minimum(duck[i:i + len(dip)], dip[:size - i])
    pads *= duck
    for c in cues:
        x, before = cue_sound(c["kind"], c["v"])
        x = fade(x.copy(), 0.002, 0.05)
        put(dry, x, c["t"] - before, 0.75)
        put(wet, x, c["t"] - before, 0.22 if c["kind"] != "riser" else 0.05)
    # a room: noise that dies in two seconds, different on each side
    t = time_of(2.2)
    n = 1 << int(np.ceil(np.log2(size + len(t))))
    send = wet + 0.35 * pads
    room = np.stack([band(RNG.normal(size=len(t)), 250, 5200) * np.exp(-t * 2.9) for _ in range(2)])
    room /= np.sqrt((room ** 2).sum(1, keepdims=True))
    verb = np.fft.irfft(np.fft.rfft(send, n) * np.fft.rfft(room, n), n)[:, :size]
    mix = np.tanh(0.8 * (dry + pads + 0.55 * verb))[:, :int(seconds * SR)]
    mix = fade(mix, 0.01, 1.2) / np.abs(mix).max() * 0.9
    with wave.open(str(out), "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes((mix.T * 32767).astype("<i2").tobytes())
