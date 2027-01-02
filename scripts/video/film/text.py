"""What the voice says in the two films, sentence by sentence. voice.py reads it aloud and writes said/<film>.json: when each word is heard.

  python3 scripts/video/film/text.py      writes said/*.json with guessed times, to work on the pictures before there is a voice
"""
import json
import re
from pathlib import Path

# name of the sentence, silence before it, what is said (Blin, Chutes, Bittensor: written as they are heard)
FILMS = {
    "pitch": [
        ("grew", 1.3, "In one year, the amount of AI that Google serves grew almost seven times."),
        ("open", .7, "And it is moving to open models, the ones anyone can download. On OpenRouter, they went from a third of the traffic, to more than three quarters."),
        ("large", 1.3, "But the best of them have outgrown our machines. This is one of them. And this, is a large graphics card."),
        ("trust", .7, "So a few companies run them, and you take their word for it. When researchers tested thirty-one of these services, eleven did not match the real model."),
        ("cut", 1.7, "So, we cut the model. Each machine holds a few layers. A word travels through all of them, and the answer comes out. This is Blin."),
        ("sizes", 2.3, "Small, medium, or enormous: you pick the size. You pay for that size, and soon, for the speed you want."),
        ("chutes", .8, "On Bittensor, Chutes runs on whole servers. Blin starts at one graphics card. Maybe yours. Line up enough of them, and together, they serve a model that none of them could hold."),
        ("check", 1.2, "And you don't have to trust them. Once the work is done, a layer is drawn at random, and computed again. If it doesn't match, the machine is out, and it isn't paid."),
        ("works", 1.3, "And it works. Ninety-seven gigabytes of AI, on fourteen ordinary computers. You can check that answer yourself, in your browser."),
        ("uses", 1.2, "It's for the subnets that judge their miners with AI. For the teams with a million pages to read. And for the card that sleeps in your PC."),
        ("market", 1.2, "By 2030, running AI should be a two hundred and fifty billion dollar market. The demand is there. The machines are there. Blin puts them together."),
    ],
    "demo": [
        ("live", 1.2, "This is Blin, live on Bittensor's test network. Today, it serves a small model, cut between two machines. Let's ask it something."),
        ("receipt", 1.5, "Every answer comes with a receipt: who worked, and on which layers. So I take one of these layers, and compute it again, here, on my own computer. It matches."),
        ("cheat", 2.0, "Now, let's cheat. This machine runs a lighter copy of the model, to save memory. The answer still looks right. But the numbers don't. It's out."),
        ("unplug", 1.1, "Let's kill a machine, in the middle of a sentence. Another one takes its place, and the answer goes on, with the right next word."),
        ("big", 1.9, "Now, a big one. DeepSeek V4 Flash: two hundred and ninety-one billion parameters, ninety-seven gigabytes. We cut it in fourteen, on free computers from GitHub, without a single graphics card. It's slow, but it answers. And all fourteen machines were checked."),
        ("numbers", 1.45, "In seventy-five hours on the test network: thirty-five thousand answers, twenty-six thousand checks, and not one honest machine accused."),
        ("next", 1.8, "On large graphics cards, we calculate a hundred and sixty-five thousand tokens per second, for ten thousand people at once. That's the next test."),
        ("yours", 1.3, "All of it is open source. Run it. Check it. Try to break it."),
    ],
}
# silence added after a word, when the eye needs a moment
HOLD = {
    "pitch": {("check", "again."): .5, ("works", "computers."): .5, ("uses", "AI."): .4, ("uses", "read."): .4},
    "demo": {("receipt", "layers."): .7, ("cheat", "right."): .6, ("cheat", "don't."): .7, ("unplug", "sentence."): .7, ("big", "gigabytes."): 1, ("big", "answers."): 1.45, ("numbers", "answers,"): .5, ("numbers", "checks,"): .8, ("next", "once."): .9},
}
HERE = Path(__file__).resolve().parent


def write(film, sentences, tail=3.5):
    """sentences: {name: (start, [[word, from, to], …])}, in seconds of the film."""
    out = {"seconds": round(max(w[2] for _, ws in sentences.values() for w in ws) + tail, 2), "said": {k: {"at": round(a, 3), "words": [[w, round(x, 3), round(y, 3)] for w, x, y in ws]} for k, (a, ws) in sentences.items()}}
    (HERE / "said").mkdir(exist_ok=True)
    (HERE / "said" / f"{film}.json").write_text(json.dumps(out, indent=0) + "\n")
    return out["seconds"]


def captions(film):
    """said/<film>.json as an .srt: short lines, cut where the sentence breathes."""
    lines, now = [], []
    for s in json.loads((HERE / "said" / f"{film}.json").read_text())["said"].values():
        for i, w in enumerate(s["words"]):
            now.append(w)
            n, rest = len(" ".join(x[0] for x in now)), s["words"][i + 1:]
            if not rest or w[0][-1] in ".?:" or (w[0][-1] == "," and n > 24) or n + len(rest[0][0]) > 46:
                lines.append(now)
                now = []

    def at(t):
        return f"{int(t // 3600):02}:{int(t // 60 % 60):02}:{int(t % 60):02},{int(t * 1000 % 1000):03}"
    ends = [min(ws[-1][2] + .35, after[0][1] - .02) for ws, after in zip(lines, lines[1:])] + [lines[-1][-1][2] + .6]
    return "\n".join(f"{i}\n{at(ws[0][1])} --> {at(e)}\n{' '.join(w[0] for w in ws).replace('Blin', 'BLIN')}\n" for i, (ws, e) in enumerate(zip(lines, ends), 1))


if __name__ == "__main__":
    for film, lines in FILMS.items():
        t, said = 0., {}
        for name, before, text in lines:
            t += before
            start, words = t, []
            for w in text.split():
                d = .13 + .047 * len(re.sub(r"\W", "", w))
                words.append([w, t, t + d])
                t += d + (.42 if w[-1] in ".:?" else .2 if w[-1] == "," else .02)
            said[name] = (start, words)
        print(film, write(film, said), "s,", sum(len(x[2].split()) for x in lines), "words")
