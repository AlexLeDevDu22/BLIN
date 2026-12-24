"""The network on a virtual clock: the real router and the real worker loop, but a simulated engine and simulated
links, so that a minute of network takes a second, always the same one, whatever this computer can do.

    uv run python scripts/bench.py --record                # once per model: what it answers, and what its draft head proposes
    uv run python scripts/bench.py                         # the six devices of docker/compose.yml
    uv run python scripts/bench.py --without mtp           # what speculation brings
    uv run python scripts/bench.py --lines docs/perf/x.json  # the lines of a run of scripts/bench_network.py, to compare

The engine does no arithmetic. It knows every answer in advance (the trace), takes the time a real device was measured
to take for each pass (blin/timing.py), and sends frames of the true size.
"""
import argparse
import asyncio
import itertools
import json
import selectors
import statistics
import sys
from pathlib import Path
from functools import partial
from types import SimpleNamespace

import numpy as np
from websockets.protocol import State

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import blin.router  # noqa: E402
import blin.worker  # noqa: E402
from blin.engines import MAX_DRAFT, TOP_K, model_profile  # noqa: E402
from blin.links import WARM_S, Peers  # noqa: E402
from blin.planner import CTX_PER_SEQ, SLOTS, line_slots, plan  # noqa: E402
from blin.router import GAP, OPTIMIZATIONS, GenerateRequest, Router, Worker  # noqa: E402
from blin.timing import Timing  # noqa: E402
from scripts.bench_network import CHAT, LONG, PROMPTS, TOKENS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SETTLE_S, FULL_S = 20, 60  # the full network: seconds before counting, then seconds counted
TRACE_TOKENS, TRACE_DRAFTS = 256, 8
FRAME_MS = 6.0  # a hop besides compute and network, as measured in Docker on a Mac: its virtual machine, Python, WebSocket


# ---- the virtual clock ----

class Loop(asyncio.SelectorEventLoop):
    """Instead of waiting for the next thing to do, jumps to it."""

    def __init__(self):
        self.now = 1000.0
        super().__init__(Jump(self))

    def time(self):
        return self.now


class Jump(selectors.DefaultSelector):
    def __init__(self, loop):
        super().__init__()
        self.loop, self.turns = loop, 0

    def select(self, timeout=None):
        if timeout is None:
            raise RuntimeError("everything waits, and nothing is planned")
        self.loop.now += max(timeout, 0)
        self.turns += 1
        return super().select(0) if self.turns % 64 == 0 else []  # nothing real is awaited but a Ctrl-C


clock = SimpleNamespace(perf_counter=lambda: asyncio.get_running_loop().time(), time=lambda: asyncio.get_running_loop().time(),
                        monotonic=lambda: asyncio.get_running_loop().time())


# ---- the model ----

class Trace:
    """Greedy answers of the real model and, after each of their tokens, the next ones its draft head proposes."""

    def __init__(self, path: Path):
        z = np.load(path)
        self.prompts = [tuple(z["prompt"][a:b]) for a, b in zip(z["prompt_at"], z["prompt_at"][1:])]
        self.answers, self.drafts, self.p = z["answers"], z["drafts"], z["p"]
        self.which = {p: i for i, p in enumerate(self.prompts)}

    @staticmethod
    def path(model: str) -> Path:
        return ROOT / f"docs/perf/trace-{model}.npz"

    def after(self, ids: list[int]) -> tuple[int, np.ndarray, np.ndarray]:
        """(next token, drafts after it, their probabilities) for a text: the one of the longest prompt it starts with,
        since a conversation starts with the one before. After a wrong draft, whatever the model would say is thrown away."""
        n, i = max(((len(p), i) for p, i in self.which.items() if tuple(ids[:len(p)]) == p), default=(0, 0))
        if not n or len(ids) - n >= self.answers.shape[1]:
            return 0, np.empty(0, int), np.empty(0)
        return int(self.answers[i, len(ids) - n]), self.drafts[i, len(ids) - n], self.p[i, len(ids) - n]


def record(model: str, quant: str, path: Path):
    from blin.engines import DRAFT_VOCAB, LlamaCppShard, Spec, gguf_path

    router = Router(model)
    sh = LlamaCppShard(gguf_path(model, quant), 0, -1, draft_vocab=DRAFT_VOCAB)
    shape, prompts, talk = (len(PROMPTS) + len(CHAT), TRACE_TOKENS), [], []
    answers, drafts, p = np.zeros(shape, np.int32), np.full((*shape, TRACE_DRAFTS), -1, np.int32), np.zeros((*shape, TRACE_DRAFTS), np.float32)
    for i, (name, q) in enumerate([*PROMPTS.items(), *(("chat turn", q) for q in CHAT)]):
        talk = [*talk, {"role": "user", "content": q}] if i >= len(PROMPTS) else [{"role": "user", "content": q}]
        prompts.append(router.encode(GenerateRequest(messages=talk)))
        x, pos = np.array(prompts[i], np.int32), 0
        for k in range(TRACE_TOKENS):
            s = Spec.read(sh.forward(0, pos, x, "s", check=0, draft=TRACE_DRAFTS))
            answers[i, k], drafts[i, k, :len(s.drafts)], p[i, k, :len(s.p)] = s.topk[0][0], s.drafts, s.p
            pos, x = pos + len(x), np.array([answers[i, k]], np.int32)
            if answers[i, k] in router.tok.ends:
                break
        if i == len(PROMPTS) - 1:
            talk = []
        elif i >= len(PROMPTS):  # the conversation goes on after an answer as long as the ones of the measure
            said = [t for t in answers[i, :min(k + 1, TOKENS)].tolist() if t not in router.tok.ends]
            talk = [*talk, {"role": "assistant", "content": router.tok.decode(said)}]
        print(f"{name:>10}: {len(prompts[i])} tokens read, {k + 1} written", flush=True)
    sh.close()
    np.savez_compressed(path, prompt=np.concatenate(prompts), prompt_at=np.cumsum([0] + [len(q) for q in prompts]),
                        answers=answers, drafts=drafts, p=p)
    print(f"written to {path}")


# ---- the devices ----

class Engine:
    """A shard that computes nothing: the hidden state of a token is its id, in base 16, which every device hands on."""
    n_vocab, max_draft, drafts = 248320, MAX_DRAFT, True

    def __init__(self, trace: Trace, l0: int, l1: int, prof: dict, timing: Timing):
        self.trace, self.l0, self.l1, self.n_layer, self.timing = trace, l0, l1, prof["n_layer"], timing
        self.first, self.last, self.n_embd, self.moe = l0 == 0, l1 == self.n_layer, prof["n_embd"], prof["moe"]
        self.takes, after = (tuple(prof["cuts"][l] or ()) if 0 < l < self.n_layer else () for l in (l0, l1))
        self.gives = tuple(p for p in after if p not in self.takes)  # the others only go through it
        self.w_in, self.w_out = (sum(p.width for p in parts) for parts in (self.takes, self.gives))
        self.texts: dict[int, list[int]] = {}
        self.due = self.busy = 0.0  # ms of compute: not waited for yet, and in all
        self.passes = 0

    def run(self, jobs):
        y = [self.one(j) if j["pos"] <= len(self.texts.get(j["seq"], [])) else RuntimeError(GAP) for j in jobs]
        if asked := [i for i, j in enumerate(jobs) if self.last and j.get("draft") and j.get("check", 0) >= 0 and not isinstance(y[i], Exception)]:
            for i, n in zip(asked, blin.worker.rounds([jobs[i] for i in asked], [y[i] for i in asked])):  # the group may stop before
                more = max(int(y[i][1]) - n, 0)
                y[i] = np.concatenate([y[i][:1], [y[i][1] - more], y[i][2:len(y[i]) - 2 * more]])
        right = [(j, r) for j, r in zip(jobs, y) if not isinstance(r, Exception)]
        ms = blin.worker.pass_ms(self.timing, self, *zip(*right)) if right else 0.0
        self.due, self.busy, self.passes = self.due + ms, self.busy + ms, self.passes + 1
        return y

    def one(self, j):
        x = j["x"]
        ids = np.asarray(x) if self.first else (np.rint(x[:, :5]).astype(int) << np.arange(0, 20, 4)).sum(1)
        text = self.texts.setdefault(j["seq"], [])
        text[j["pos"]:] = ids.tolist()
        if not self.last:
            h, at = np.zeros((len(ids), self.w_out), np.float32), 0
            for part in self.gives:
                h[:, at:at + 5] = ids[:, None] >> np.arange(0, 20, 4) & 15
                at += part.width
            return h
        check, rows = j.get("check", 0), []
        if check < 0:  # a piece of prompt
            return np.zeros(2, np.float32)
        for kept in range(check + 1):
            token, drafts, p = self.trace.after(text[:len(text) - check + kept])
            rows.append(np.concatenate([[token], np.arange(1, TOP_K) + token, np.arange(TOP_K, 0, -1)]))
            if kept == check or token != text[len(text) - check + kept]:
                break
        if j["out"] == "k":
            return np.float32(rows[0])
        n = 0
        while n < min(j.get("draft", 0), len(drafts)) and drafts[n] >= 0 and np.prod(p[:n + 1]) >= j.get("min_p", 0):
            n += 1
        return np.float32(np.concatenate([[kept, n], *rows, np.stack([drafts[:n], p[:n]], 1).ravel()]))

    def reset(self, seq):
        self.texts.pop(seq, None)

    def close(self):
        pass


class Link:
    """A device's connection: what it sends waits its turn on the upload, then travels for half a round trip."""

    def __init__(self, rtt_ms: float, up_mbit: float):
        self.inbox, self.outbox, self.rtt, self.up, self.free, self.bytes = asyncio.Queue(), asyncio.Queue(), rtt_ms, up_mbit, 0.0, 0
        self.down, self.windows = 0.0, {}

    async def send_bytes(self, data):  # the router's side
        loop = asyncio.get_running_loop()
        self.down = max(loop.time() + (self.rtt + FRAME_MS) / 2000, self.down + 1e-9)  # frames keep their order
        loop.call_at(self.down, self.inbox.put_nowait, data)

    async def receive_bytes(self):
        return await self.outbox.get()

    def __aiter__(self):  # the device's side
        return self

    async def __anext__(self):
        return await self.inbox.get()

    async def send(self, data):
        size = self.size(data)
        self.bytes += size
        self.leave(size, self.rtt, partial(self.outbox.put_nowait, data))

    size = staticmethod(len)

    def leave(self, left: int, rtt: float, arrive, to=None):
        """So many bytes go to the validator, or to another device. A connection starts slowly: 14 KB, then twice as much after each
        round trip; it loses half of that each time it stays silent for longer than TCP waits for an answer. Between two
        devices, a beat prevents it (blin/links.py)."""
        loop, waits = asyncio.get_running_loop(), 0.0
        window, last = self.windows.get(to, (14600, 0.0))
        pause = (loop.time() - last) / (WARM_S if to else 0.2 + rtt / 1000)
        window = max(window / 2 ** min(int(pause), 20), 14600)
        if self.free < loop.time():
            while left > window and window * 8 / self.up / 1e3 < rtt:
                left, window, waits = left - window, window * 2, waits + rtt / 1000
        self.free = max(loop.time(), self.free) + waits + left * 8 / self.up / 1e6
        self.windows[to] = window, self.free
        loop.call_at(self.free + (rtt + FRAME_MS) / 2000, arrive)


class Direct(Peers):
    """The direct links of a simulated device (blin/links.py): the states take the same upload, then the way to the next one."""

    def __init__(self, name: str, link: Link, known: dict, trip):
        """known: the links of all devices, by name. trip(a, b): the round trip between two of them, in ms."""
        super().__init__()
        self.name, self.link, self.known, self.trip = name, link, known, trip
        known[name] = self

    async def reach(self, others):
        ms = [self.trip(self.name, host) for host, _ in others]
        await asyncio.sleep(max(ms, default=0) / 1000)
        return {"ms": ms}

    async def dial(self, h):
        self.leave()
        other, ms = self.known[h["host"]], self.trip(self.name, h["host"])
        await asyncio.sleep(3 * ms / 1000)

        def put(what):
            p, states = what
            self.link.leave(len(states), ms, lambda: other.caller == caller and other.arrive(p, 1, states), h["link"])
        if not (caller := other.caller) or caller[0] != h["link"]:
            raise ConnectionError("it expects somebody else")
        self.way = h["link"], SimpleNamespace(state=State.OPEN), SimpleNamespace(put_nowait=put)
        return {"rtt_ms": ms}


def compose_devices() -> list[dict]:
    """The simulated devices of docker/compose.yml."""
    import yaml

    out = []
    for s in yaml.safe_load((ROOT / "docker/compose.yml").read_text())["services"].values():
        cmd, env = s.get("command", []), s.get("environment", {})
        if "blin.miner" in cmd and "--like" in cmd:
            arg = lambda flag: cmd[cmd.index(flag) + 1]
            out.append({"name": arg("--label"), "slow": float(arg("--slow")), "like": "gpu" if arg("--like") == "gpu" else "cpu",
                        "rtt_ms": float(env["RTT_MS"]), "up_mbit": float(env["UP_MBIT"]), "mem_mib": int(s["mem_limit"][:-1]) * 0.95})
    return out


class Network:
    """The router, and a line of simulated devices for each line of the plan."""

    def __init__(self, devices: list[dict], model="qwen3.5-0.8b", quant="Q8_0", without=(), lines=None):
        self.trace, kernels = Trace(Trace.path(model)), "cpu-start" if "kernels" in without else "cpu"
        self.router = Router(model, slots=SLOTS, without=[w for w in without if w != "kernels"])
        self.router.max_ctx = CTX_PER_SEQ
        prof = model_profile(model, quant, CTX_PER_SEQ * SLOTS, SLOTS)
        self.timing = {d["name"]: Timing(kernels if d["like"] == "cpu" else d["like"], d["slow"]) for d in devices}
        workers = {}
        for i, d in enumerate(devices):
            w = workers[d["name"]] = Worker(Link(d["rtt_ms"], d["up_mbit"]), {"name": d["name"], "gpu": d["like"] == "gpu", "mem_mib": d["mem_mib"]})
            w.uid, w.unit_ms, w.base_ms, w.up_ms = i, self.timing[d["name"]].layer_ms(1), d["rtt_ms"] + FRAME_MS, 8.192 / d["up_mbit"]
        self.devices = {name: self.router.device(w) for name, w in workers.items()}
        if lines is None:
            chains, _ = plan(list(self.devices.values()), prof)
            lines = [[(d.id, a, b) for d, a, b in c] for c in chains]
        self.slots = [line_slots([(self.devices[name], a, b) for name, a, b in line], prof) for line in lines]
        self.lines, self.engines, self.tasks, self.line_of = lines, {}, [], {}
        for i, (line, slots) in enumerate(zip(lines, self.slots)):
            for name, l0, l1 in line:
                t, w = self.timing[name], workers[name]
                engine = self.engines[name] = Engine(self.trace, l0, l1, prof, t)
                holder = blin.worker.Holder()
                holder.engine = engine
                holder.info = blin.worker.shard_info(engine, "trace", model, quant, (l1 - l0) * t.layer_ms(1), slots)
                holder.batcher = blin.worker.Batcher(t, engine, slots)
                w.line = self.line_of[w.uid] = i
                w.set_shard(holder.info)
                self.tasks += [asyncio.create_task(self.router.pump(w)), asyncio.create_task(
                    blin.worker.session(w.ws, holder, lambda fn, *args, e=engine: self.compute(e, fn, *args)))]

    @staticmethod
    async def compute(engine, fn, *args):
        y = fn(*args)
        ms, engine.due = engine.due, 0.0
        if ms:
            await asyncio.sleep(ms / 1000)
        return y

    async def ask(self, prompt: str, tokens: int, emit=None) -> dict:
        return await self.router.generate(GenerateRequest(prompt=prompt, max_tokens=tokens), emit)

    async def talk(self) -> list[dict]:
        """A conversation: each question is asked with all that was said before."""
        said, answers = [], []
        for q in CHAT:
            said.append({"role": "user", "content": q})
            answers.append(await self.router.generate(GenerateRequest(messages=said, max_tokens=TOKENS)))
            said.append({"role": "assistant", "content": answers[-1]["text"]})
        return answers

    async def fill(self, tokens: int) -> tuple[int, dict[str, float]]:
        """Every slot always taken: tokens written, and share of the time each device computes, in FULL_S seconds after
        a warm-up."""
        loop, questions, many = asyncio.get_running_loop(), itertools.cycle(PROMPTS.values()), []
        start, work = loop.time() + SETTLE_S, lambda: {name: e.busy for name, e in self.engines.items()}
        self.made = [0] * len(self.lines)  # tokens of each line

        def count(kind, **d):
            if kind == "token" and start <= loop.time() < start + FULL_S:
                self.made[self.line_of[d["detail"][0]["uid"]]] += d["made"]

        async def user():
            while True:
                many.append(await self.ask(next(questions), tokens, count))

        users = [asyncio.create_task(user()) for _ in range(sum(self.slots))]
        await asyncio.sleep(SETTLE_S)
        before = work()
        await asyncio.sleep(FULL_S)
        for u in users:
            u.cancel()
        self.many, after = many, work()
        return sum(self.made), {name: (after[name] - before[name]) / 1000 / FULL_S for name in after}

    async def measure(self, tokens: int = 128) -> dict:
        """One question at a time, then a full network."""
        res = {}
        await asyncio.sleep(0.01)
        self.single = single = {k: await self.ask(p, tokens) for k, p in PROMPTS.items()}
        self.chat = await self.talk()
        made, self.busy = await self.fill(tokens)
        res["tok_s_one"] = round(sum(r["tokens"] - 1 for r in single.values()) / sum((r["tokens"] - 1) / r["decode_tok_s"] for r in single.values()), 2)
        res["tok_s_full"] = round(made / FULL_S, 2)
        res["ttft_ms"] = round(statistics.median(r["ttft_ms"] for k, r in single.items() if k != LONG))
        res["ttft_long_ms"] = round(single[LONG]["ttft_ms"])
        res["ttft_chat_ms"] = round(statistics.median(r["ttft_ms"] for r in self.chat[1:]))
        res["tok_per_compute_s"] = round(made / FULL_S / sum(self.busy.values()), 2)
        res["tokens_per_pass"] = round(statistics.mean(r["tokens_per_pass"] for r in single.values()), 2)
        res["tok_s_by_prompt"] = {k: r["decode_tok_s"] for k, r in single.items()}
        return res


def simulate(devices, tokens=TOKENS, **kw) -> tuple[dict, Network]:
    async def go():
        blin.router.time = blin.worker.time = clock
        net = Network(devices, **kw)
        res = await net.measure(tokens)
        for r, answer in zip([*net.single.values(), *net.chat], net.trace.answers):  # the speed must never change it
            assert r["token_ids"] == answer[:r["tokens"]].tolist(), "the answer changed"
        for t in net.tasks:
            t.cancel()
        return res, net

    with asyncio.Runner(loop_factory=Loop) as runner:
        return runner.run(go())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="qwen3.5-0.8b")
    ap.add_argument("--quant", default="Q8_0")
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--without", default="", help=f"switch optimizations off, separated by commas: {', '.join(OPTIMIZATIONS)}, "
                                                  "and kernels: the engine as it was on CPUs")
    ap.add_argument("--lines", help="a result of scripts/bench_network.py: same devices on the same layers")
    ap.add_argument("--tokens", type=int, default=TOKENS)
    a = ap.parse_args()
    if a.record:
        return record(a.model, a.quant, Trace.path(a.model))
    devices, lines = compose_devices(), None
    if a.lines:
        run = json.loads(Path(a.lines).read_text())
        lines = [[(d["name"], *d["layers"]) for d in line] for line in _lines(run["devices"])]
    res, net = simulate(devices, a.tokens, model=a.model, quant=a.quant, lines=lines,
                        without=[w for w in a.without.split(",") if w])
    for line, slots in zip(net.lines, net.slots):
        print("line:", " → ".join(f"{name} [{l0},{l1})" for name, l0, l1 in line), f"with {slots} slots")
    print(json.dumps(res, indent=1))


def _lines(devices: list[dict]) -> list[list[dict]]:
    """The lines of a finished run, from the layers of its devices."""
    left, lines = sorted(devices, key=lambda d: d["layers"]), []
    while left:
        line, at = [], 0
        while d := next((d for d in left if d["layers"][0] == at), None):
            line.append(d)
            left.remove(d)
            at = d["layers"][1]
        if not line:
            break
        lines.append(line)
    return lines


if __name__ == "__main__":
    main()
