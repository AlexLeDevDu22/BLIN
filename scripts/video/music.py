"""The soundtrack of the demo video, synthesised here from nothing: no sample, no licence.

120 beats a minute, D minor. build.py gives it the scenes and the cues of film.js (what lands when);
SCORE says which instruments play in each scene. Every sound is a sum of sines or shaped noise.
"""
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

SR, BEAT, BAR = 48000, 0.5, 2.0
RNG = np.random.default_rng(7)
CHORDS = [(50, 57, 60, 65, 69), (46, 53, 58, 62, 69), (53, 57, 60, 65, 72), (48, 55, 60, 64, 67)]  # Dm7 Bbmaj7 F C
DARK = [(50, 57, 62, 65, 69), (50, 57, 62, 65, 68), (46, 53, 58, 62, 65), (45, 52, 57, 61, 64)]  # Dm Dm(b5) Bb A
TUNE = [[(0, 74, 1.5), (1.5, 72, .5), (2, 69, 2)], [(0, 77, 1.5), (1.5, 74, .5), (2, 70, 2)],  # (beat, note, beats), bar by bar
        [(0, 72, 1.5), (1.5, 69, .5), (2, 77, 2)], [(0, 76, 1.5), (1.5, 74, .5), (2, 72, 1), (3, 67, 1)]]
FULL = "pad arp bass kick clap hat lead"
RISE = ("pay", "grow", "real", "iphone")  # these scenes play the same chords in a brighter order: Bb C Dm F
SCORE = {  # scene -> (from, to, instruments), in seconds of the scene
    "hook": [(0, 4, "low heart"), (4, 6, "low arp heart"), (6, 9.5, "pad arp hat")],
    "title": [(0, 6, FULL)],
    "idea": [(0, 5, "pad arp"), (5, 9, "pad arp bass"), (9, 14, "pad arp bass kick"), (14, 20, "pad arp bass kick clap hat")],
    "models": [(0, 5, "pad arp bass hat"), (5, 9.5, "pad arp bass kick hat"), (9.5, 14, "pad arp bass kick clap hat")],
    "join": [(0, 4, "pad arp bass kick"), (4, 11.5, "pad arp bass kick hat"), (12, 18, FULL)],
    "flow": [(0, 3, "pad bass kick hat"), (3.5, 12.5, "low drops"), (13.5, 18, FULL)],
    "load": [(0, 2.5, "low bass"), (2.5, 7, "pad arp bass kick hat"), (7.5, 14, FULL)],
    "ask": [(0, 2, "low"), (2, 7, "pad arp bass hat"), (7, 20, "pad arp bass kick clap hat")],
    "check": [(0, 3, "low bass heart"), (3, 11.5, "pad arp bass kick hat"), (12, 16, "pad arp bass kick clap hat")],
    "pay": [(0, 9, "pad arp bass kick hat"), (9, 12.5, "pad arp bass"), (12.5, 18, FULL)],
    "grow": [(0, 1.5, "pad bass kick"), (1.5, 8, "pad arp bass kick clap hat"), (8.5, 12, FULL)],
    "unplug": [(0, 6, "pad arp bass kick clap hat"), (8, 14, "low heart"), (14, 22, FULL)],
    "cheat": [(2, 11.5, "dark pad bass half tick"), (12.5, 16, "low heart"), (16, 20, "pad arp bass kick clap hat")],
    "real": [(0, 2, "low"), (2, 8.5, "pad arp bass hat"), (8.5, 16.5, "pad arp bass kick hat"), (16.5, 19.5, "pad arp bass kick clap hat"), (20, 28, FULL)],
    "iphone": [(0, 4.5, "pad arp hat"), (4.5, 12, "pad arp bass kick hat"), (12, 19.5, "pad arp bass kick clap hat"), (19.5, 28, FULL)],
    "clients": [(0, 6, "pad arp bass hat"), (6, 14, "pad arp bass kick hat")],
    "close": [(0, 4.5, "low"), (4.5, 8, "pad arp hat"), (8, 16, FULL)],
}


def hz(note):
    return 440 * 2 ** ((note - 69) / 12)


def time_of(seconds):
    return np.arange(int(seconds * SR)) / SR


def fade(x, a=0.005, r=0.02):
    """Short slopes at both ends: no click."""
    n, m = max(int(a * SR), 1), max(int(r * SR), 1)
    x[..., :n] *= np.linspace(0, 1, n)
    x[..., -m:] *= np.linspace(1, 0, m)
    return x


def band(x, low, high):
    """Keeps the frequencies between low and high, with soft shoulders."""
    f = np.fft.rfftfreq(x.shape[-1], 1 / SR)
    g = 1 / (1 + (low / np.maximum(f, 1)) ** 4) / (1 + (f / high) ** 4)
    return np.fft.irfft(np.fft.rfft(x) * g, x.shape[-1])


def sweep(seconds, f0, f1, width=0.9):
    """Noise whose colour moves from f0 to f1 Hz."""
    n, size = int(seconds * SR), 4096
    out, win, f = np.zeros(n + size), np.hanning(size), np.fft.rfftfreq(size, 1 / SR)
    for i in range(0, n, size // 4):
        c = f0 * (f1 / f0) ** (i / n)
        out[i:i + size] += win * np.fft.irfft(np.fft.rfft(RNG.standard_normal(size) * win) * np.exp(-(np.log2(np.maximum(f, 1) / c) / width) ** 2), size)
    return out[:n]


@lru_cache(None)
def voice(note, seconds, bright, decay=0.0, detune=0.0, seed=0):
    """A saw made of sines (so it never aliases); `bright` Hz is where it fades, `decay` dulls it with time."""
    t, f, out = time_of(seconds), hz(note) * 2 ** (detune / 1200), 0
    rng = np.random.default_rng(note * 31 + seed)
    for k in range(1, min(int(15000 / f), 48) + 1):
        a = 1 / k / (1 + (k * f / bright) ** 2)
        if a < 1e-3:
            break
        out = out + a * np.sin(2 * np.pi * k * f * t + rng.uniform(0, 6.283)) * (np.exp(-t * decay * (0.6 + 0.4 * k)) if decay else 1)
    return out


@lru_cache(None)
def chord(notes, seconds, bright):
    """A wide pad: five notes, three voices each, spread between the ears."""
    out = np.zeros((2, int(seconds * SR)))
    for n in notes:
        for j, d in enumerate((-9, 2, 11)):
            v, pan = voice(n, seconds, bright, 0.0, d, j), 0.5 + 0.42 * (j - 1)
            out += np.stack([v * np.cos(pan * 1.57), v * np.sin(pan * 1.57)])
    return fade(out, 0.12, 0.35) * 0.09


@lru_cache(None)
def drum(kind):
    if kind == "kick":
        t = time_of(0.42)
        return np.sin(2 * np.pi * (46 * t + 5.2 * (1 - np.exp(-t * 32)))) * np.exp(-t * 8.5) + 0.25 * np.exp(-t * 400) * RNG.standard_normal(len(t))
    if kind == "clap":
        t = time_of(0.3)
        e = sum(np.exp(-np.maximum(t - d, 0) * k) * (t >= d) for d, k in ((0, 140), (0.011, 140), (0.023, 19)))
        return band(RNG.standard_normal(len(t)), 900, 6500) * e * 0.9
    if kind == "hat":
        t = time_of(0.07)
        return band(RNG.standard_normal(len(t)), 8000, 16000) * np.exp(-t * 75)
    if kind == "open":
        t = time_of(0.24)
        return band(RNG.standard_normal(len(t)), 7000, 15000) * np.exp(-t * 16)
    if kind == "boom":
        t = time_of(2.6)
        low = np.sin(2 * np.pi * (34 * t + 4 * (1 - np.exp(-t * 14)))) * np.exp(-t * 1.9)
        return low + 0.35 * band(RNG.standard_normal(len(t)), 120, 2400) * np.exp(-t * 7)
    raise KeyError(kind)


class Mix:
    def __init__(self, seconds):
        self.n = int((seconds + 4) * SR)
        self.music, self.drums, self.fx, self.wet = (np.zeros((2, self.n)) for _ in range(4))
        self.kicks = []

    def put(self, bus, x, at, gain=1.0, pan=0.0, wet=0.0):
        i = int(round(at * SR))
        if x.ndim == 1:
            x = np.stack([x * np.cos((pan + 1) * np.pi / 4), x * np.sin((pan + 1) * np.pi / 4)]) * 1.25
        if i < 0:
            x, i = x[:, -i:], 0
        x = x[:, :max(self.n - i, 0)] * gain
        bus[:, i:i + x.shape[1]] += x
        if wet:
            self.wet[:, i:i + x.shape[1]] += x * wet

    def play(self, at, end, what, order=(0, 1, 2, 3), up=0):
        """One stretch of the score, beat by beat; the bars are those of the film, not of the scene."""
        what = what.split()
        full = "lead" in what
        chords = [tuple(n + up for n in (DARK if "dark" in what else CHORDS)[i]) for i in order]
        tune = [[(b, n + up, d) for b, n, d in TUNE[i]] for i in order]
        t = at
        while t < end - 0.01:  # the harmony, bar by bar
            bar = int(t / BAR + 1e-6)
            stop, notes = min((bar + 1) * BAR, end), chords[bar % 4]
            d = stop - t
            if "low" in what:
                self.put(self.music, chord(notes[:3], d + 0.35, 420), t, 0.9, wet=0.5)
            if "pad" in what:
                self.put(self.music, chord(notes, d + 0.35, 2600 if full else 700 if "dark" in what else 1300), t, 0.95, wet=0.35)
            t = stop
        for i in range(int(np.ceil(at / BEAT * 4 - 1e-6)), int(np.ceil(end / BEAT * 4 - 1e-6))):  # sixteenths
            t, s, bar = i * BEAT / 4, i % 16, int(i // 16)
            notes = chords[bar % 4]
            if "arp" in what:
                n = [notes[j] for j in (0, 2, 3, 4, 2, 3, 4, 1)][s % 8] + (24 if s in (3, 6, 11, 14) else 12)
                v = fade(voice(n, 0.5, 4200 if full else 2600, 7.0).copy())
                for k, g in enumerate((1, 0.42, 0.18)):  # an echo, from ear to ear
                    self.put(self.music, v, t + k * 0.375, 0.16 * g * (1.15 if s % 4 == 0 else 0.85), pan=(0.15, -0.75, 0.75)[k], wet=0.35)
            if "drops" in what and s % 8 == 0:
                self.put(self.music, fade(voice(notes[(s // 8 + 2) % 5] + 24, 1.6, 1500, 2.6).copy()), t, 0.2, pan=0.5 * (-1) ** (s // 8), wet=1.2)
            if "bass" in what and (s in (0, 3, 6, 8, 11, 14) if "half" not in what else s in (0, 6, 10)):
                v = voice(notes[0] - 12, 0.34, 700 if full else 420, 4.0)
                sub = np.sin(2 * np.pi * hz(notes[0] - 12) * time_of(0.34)) * np.exp(-time_of(0.34) * 5)
                self.put(self.music, fade(0.42 * v + 0.5 * sub), t, 0.6 if full else 0.48)
            if "lead" in what:
                for b, n, length in tune[bar % 4]:
                    if b * 4 == s:
                        v = sum(voice(n, length * BEAT + 0.1, 4500, 0.5, d, 5 + j) for j, d in enumerate((-7, 6))) + 0.5 * voice(n - 12, length * BEAT + 0.1, 2200, 0.5)
                        self.put(self.music, fade(v.copy(), 0.012, 0.09), t, 0.12, wet=0.6)
                        self.put(self.music, fade(v.copy(), 0.012, 0.09), t + 0.375, 0.035, pan=-0.7, wet=0.6)
            if ("kick" in what and s % 4 == 0) or ("half" in what and s in (0, 10)):
                self.put(self.drums, drum("kick"), t, 0.82 if full else 0.58)
                self.kicks.append(t)
            if "heart" in what and s in (0, 3):
                self.put(self.drums, drum("kick"), t, 0.5 if s == 0 else 0.3, wet=0.25)
            if ("clap" in what and s in (4, 12)) or ("half" in what and s == 8):
                self.put(self.drums, drum("clap"), t, 0.5 if full else 0.36, wet=0.22)
            if "hat" in what:
                self.put(self.drums, drum("open" if s % 4 == 2 else "hat"), t, (0.5 if s % 4 == 2 else 0.3 if s % 4 == 0 else 0.2) * (1.25 if full else 0.9), pan=0.3)
            if "tick" in what and s % 2 == 0:
                self.put(self.drums, drum("hat"), t, 0.34 if s % 4 == 0 else 0.18, pan=0.5 * (-1) ** (s // 2), wet=0.3)

    def cue(self, t, kind, v):
        """What the picture underlines."""
        fx, put = self.fx, self.put
        tone = lambda n, d, decay, bright=4000: fade(voice(n, d, bright, decay).copy())
        if kind in ("hit", "drop", "caught"):
            g = {"hit": 0.62 * v, "drop": 1.0, "caught": 1.0}[kind]
            put(fx, drum("boom"), t, 0.85 * g, wet=0.35)
            if kind != "hit" or v > 0.75:
                cym = band(RNG.standard_normal((2, int(2.2 * SR))), 4500, 14000) * np.exp(-time_of(2.2) * 2.4)
                put(fx, fade(cym), t, 0.13 * g, wet=0.5)
            if kind == "caught":
                for n in (38, 45, 46, 51):
                    put(fx, tone(n, 2.0, 1.1, 2400), t, 0.3, wet=0.4)
        elif kind in ("whoosh", "sweep"):  # its loudest moment is on the cut
            d = 0.9 if kind == "whoosh" else 0.95
            e = np.exp(-((time_of(d) - 0.45 * d) / (0.19 * d)) ** 2)
            x, p = sweep(d, 300, 3800) * e, np.linspace(-0.9, 0.9, int(d * SR))
            put(fx, np.stack([x * np.cos((p + 1) * np.pi / 4), x * np.sin((p + 1) * np.pi / 4)]), t - (0 if kind == "whoosh" else 0.13), 0.34 if kind == "sweep" else 0.4, wet=0.25)
        elif kind == "riser":
            e = (time_of(v) / v) ** 2.2
            put(fx, fade(sweep(v, 250, 7000) * e), t, 0.42, wet=0.3)
            f = 220 * 2 ** (2 * time_of(v) / v)
            put(fx, fade(np.sin(2 * np.pi * np.cumsum(f) / SR) * e), t, 0.09, wet=0.5)
            if v >= 2:
                x, step = t + v / 2, 0.125
                while x < t + v - 0.01:  # a roll, faster at the end
                    put(fx, drum("clap"), x, 0.1 + 0.28 * (x - t - v / 2) / (v / 2), wet=0.15)
                    x += step if x < t + v * 0.75 else step / 2
        elif kind == "drone":
            put(fx, fade(voice(26, 7.0, 260, 0.0).copy(), 1.5, 2.0), t, 0.22, wet=0.4)
        elif kind == "tick":
            put(fx, tone(86, 0.25, 22), t, 0.22, wet=0.5)
        elif kind == "glass":
            put(fx, tone((62, 65, 69, 72, 74, 77, 81, 84, 86, 89, 93, 96)[int(v)], 0.9, 6), t, 0.16, pan=-0.6 + v / 10, wet=0.9)
        elif kind == "note":
            put(fx, tone((74, 77, 81, 79, 84, 86)[int(v) % 6], 1.4, 3.2), t, 0.22, wet=1.0)
        elif kind == "pop":
            x = time_of(0.16)
            put(fx, np.sin(2 * np.pi * (260 + 50 * v) * x * (1 + 2.2 * x)) * np.exp(-x * 26), t, 0.42, pan=-0.5 + v / 5, wet=0.3)
        elif kind == "slice":
            x = time_of(0.5)
            put(fx, sweep(0.5, 9000, 1800, 0.6) * np.exp(-x * 9), t - 0.03, 0.8, wet=0.5)
            put(fx, tone(98, 0.7, 5, 9000), t, 0.12, wet=0.8)
        elif kind == "key":
            x = time_of(0.03)
            put(fx, band(RNG.standard_normal(len(x)), 1500, 6000) * np.exp(-x * 190), t, 0.3 * v * RNG.uniform(0.7, 1.1), pan=RNG.uniform(-0.3, 0.3), wet=0.1)
        elif kind == "click":
            x = time_of(0.05)
            for d, g in ((0, 1), (0.075, 0.6)):
                put(fx, band(RNG.standard_normal(len(x)), 900, 5000) * np.exp(-x * 130), t + d, 0.75 * g, wet=0.15)
        elif kind == "ding":
            for n, d in ((81, 0), (86, 0.09), (93, 0.18)):
                put(fx, tone(n, 1.6, 3.0), t + d, 0.2, wet=0.9)
        elif kind == "slow":  # time stretches out: down, a breath, and up again
            x = time_of(1.3)
            put(fx, fade(np.sin(2 * np.pi * np.cumsum(420 * 2 ** (-2.6 * x / 1.3)) / SR) * (1 - x / 1.3)), t - 0.6, 0.2, wet=0.8)
        elif kind == "cut":  # the power goes
            x = time_of(1.1)
            put(fx, fade(sum(np.sin(2 * np.pi * np.cumsum(k * 220 * 2 ** (-4 * x / 1.1)) / SR) / k for k in range(1, 9)) * (1 - x / 1.1) ** 0.7), t, 0.3, wet=0.4)
            put(fx, fade(voice(26, v, 180, 0.0).copy(), 1.0, 1.0), t + 0.6, 0.2, wet=0.4)
        elif kind == "shatter":
            for k in range(26):
                put(fx, tone(int(RNG.integers(88, 110)), 0.5, 14, 9000), t + RNG.exponential(0.16), 0.09 * RNG.uniform(0.4, 1), pan=RNG.uniform(-0.9, 0.9), wet=0.7)
        elif kind == "alarm":
            for k in range(4):
                put(fx, tone(51 if k % 2 else 50, 0.5, 2.2, 1500), t + k * 0.5, 0.4, pan=0.4 * (-1) ** k, wet=0.5)
            put(fx, fade(voice(26, 12.0, 240, 0.0).copy(), 0.4, 2.0), t, 0.2, wet=0.4)
        elif kind == "end":
            put(fx, drum("boom"), t, 0.7, wet=0.6)
            for n in (40, 52, 59, 64, 68, 71, 76):  # E major: it ends in the light
                put(fx, tone(n, 5.0, 0.55, 2000), t, 0.16, wet=0.8)
        else:
            raise KeyError(f"no sound for the cue {kind}")

    def master(self):
        n = 2 ** int(np.ceil(np.log2(self.n + 3 * SR)))
        t = time_of(2.8)
        room = band(RNG.standard_normal((2, len(t))), 250, 7000) * np.exp(-t * 2.6) * np.minimum(t / 0.018, 1)
        room /= np.sqrt((room ** 2).sum(axis=1, keepdims=True))
        wet = np.fft.irfft(np.fft.rfft(self.wet, n) * np.fft.rfft(room, n), n)[:, :self.n]
        duck, e = np.ones(self.n), 1 - 0.62 * np.exp(-time_of(0.42) * 9) * np.minimum(time_of(0.42) / 0.004 + 0.2, 1)
        for k in self.kicks:  # the music breathes with the kick
            i = int(k * SR)
            m = min(len(e), self.n - i)
            duck[i:i + m] = np.minimum(duck[i:i + m], e[:m])
        x = band((self.music + 0.42 * wet) * duck, 28, 17000) + self.drums + self.fx
        f = np.fft.rfftfreq(n, 1 / SR)  # some air: up to +6 dB above 3 kHz
        x = np.fft.irfft(np.fft.rfft(x, n) * (1 + 1 / (1 + (3000 / np.maximum(f, 1)) ** 2)), n)[:, :self.n]
        x = np.tanh(x / np.percentile(np.abs(x), 99.7) * 0.95)
        return x * 0.89


def compose(scenes, cues, seconds, out: Path):
    mix = Mix(seconds)
    for s in scenes:
        for a, b, what in SCORE[s["id"]]:
            # the last scene is one tone higher
            mix.play(s["at"] + a, s["at"] + b, what, (1, 3, 0, 2) if s["id"] in RISE else (0, 1, 2, 3), 2 if s["id"] == "close" else 0)
    for c in cues:
        mix.cue(c["t"], c["kind"], c["v"])
    x = mix.master()[:, :int(seconds * SR)]
    x[:, -int(0.8 * SR):] *= np.linspace(1, 0, int(0.8 * SR))
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((x.T * 32767).astype("<i2").tobytes())
