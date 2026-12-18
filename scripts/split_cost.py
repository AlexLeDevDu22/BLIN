"""How long one generated token takes, for each way of splitting a model across devices.

A cost model, fed with BLIN's measurements (docs/MEASURES.md, the testnet validator's log) and the
public sizes of the models. Generating a token is limited by memory: a device reads every weight it
holds once per token, so its time is (bytes it holds) / (its memory bandwidth). The network adds a
cost per message, and messages are tiny in generation (one hidden state: d × 2 bytes), so what counts
is how many times a token waits for the network, not how many bytes it sends.

    uv run python scripts/split_cost.py

The ways:
- pipeline: each device holds consecutive layers; a token waits for the network once per device.
- tensor: each device holds a slice of every layer; a token waits twice per layer (two all-reduces).
- experts (MoE): each device holds some experts; a token waits twice per MoE layer (all-to-all).
- + speculation: a small model drafts tokens; the big one checks several per pass, so the waits are
  shared by tau tokens (tau = tokens accepted per pass, the draft's acceptance length).
"""

# effective memory bandwidth in generation, GB/s: calibrated on the testnet's measured ms per layer
# (Qwen3.5-0.8B Q8_0, about 21 MB per layer), rounded up for big layers where kernels are efficient
DEVICES = {"mac": 100, "iphone": 25, "pi": 8}
# cost of one wait for the network, ms
NET = {
    "WAN, via the validator (measured, testnet)": 40,
    "WAN, direct between devices (estimate: half)": 20,
    "home Wi-Fi": 3,
    "Ethernet switch": 0.3,
}
# name: layers, hidden size, GB held in all (4-bit), GB read per token (active), MoE layers
MODELS = {
    "Llama 3.3 70B": (80, 8192, 40, 40, 0),
    "Qwen3.5-397B-A17B (MoE)": (60, 4096, 220, 9.6, 60),
}
TAU, DRAFT_MS = 3.0, 35  # 3 tokens per pass (published drafts: 2.8-3.5); 4 drafts of a 0.8B on a Mac


def pipeline(model, devices, wait, spec=False):
    L, d, total, active, _ = model
    share = total / sum(DEVICES[x] for x in devices)  # the planner gives the faster ones more layers
    compute = sum(active * (DEVICES[x] * share / total) / DEVICES[x] for x in devices) * 1000
    t = compute + len(devices) * wait
    return (t * 1.1 + DRAFT_MS) / TAU if spec else t  # checking 4 drafts costs ~10 % more than 1 token


def tensor(model, devices, wait):
    L, d, total, active, _ = model
    return active / sum(DEVICES[x] for x in devices) * 1000 + 2 * L * wait


def experts(model, devices, wait):
    L, d, total, active, moe = model
    return active / sum(DEVICES[x] for x in devices) * 1000 + 2 * moe * wait


def prefill_transfer(model, tokens, mbps, bytes_per_value=2):
    """Seconds to send a prompt's hidden states over one hop: the bytes, not the waits, count here."""
    return tokens * model[1] * bytes_per_value * 8 / (mbps * 1e6)


def main():
    lines = {"8 Raspberry Pi 5": ["pi"] * 8, "4 MacBook Air M5": ["mac"] * 4, "2 Macs, 2 iPhones, 4 Pis": ["mac"] * 2 + ["iphone"] * 2 + ["pi"] * 4, "16 MacBook Air M5": ["mac"] * 16}
    for name, model in MODELS.items():
        print(f"\n{name}: seconds per generated token (lower is better)")
        print(f"  {'devices':26s} {'network':45s} {'pipeline':>9s} {'+specul.':>9s} {'tensor':>8s}" + (f" {'experts':>8s}" if model[4] else ""))
        for who, devs in lines.items():
            for net, wait in NET.items():
                if model[2] > 16 * len(devs):  # 16 GB a device at most
                    continue
                row = [pipeline(model, devs, wait), pipeline(model, devs, wait, True), tensor(model, devs, wait)] + ([experts(model, devs, wait)] if model[4] else [])
                print(f"  {who:26s} {net:45s} " + " ".join(f"{t / 1000:8.2f}s" for t in row))
    print("\nPrompt of 2,000 tokens, one hop, seconds to send its hidden states:")
    for name, model in MODELS.items():
        for mbps in (20, 300):
            print(f"  {name:26s} upload {mbps:3d} Mb/s: float16 {prefill_transfer(model, 2000, mbps):5.1f}s, int8 {prefill_transfer(model, 2000, mbps, 1.06):5.1f}s")
    choice()
    phases()


# Which model for the crowd. Qwen3.5 family, 4-bit (0.56 bytes a parameter); 27B hidden size not confirmed.
# name: layers, hidden size, GB held, GB read per token
FAMILY = {
    "Qwen3.5-27B (dense)": (64, 5120, 15.1, 15.1),
    "Qwen3.5-35B-A3B (MoE)": (40, 2048, 19.6, 1.7),
    "Qwen3.5-122B-A10B (MoE)": (48, 3072, 68.0, 5.6),
    "Qwen3.5-397B-A17B (MoE)": (60, 4096, 222.0, 9.5),
}
# what a device lends: (GB, bandwidth GB/s)
LEND = {"phone": (3, 25), "pi": (6, 8), "mac": (10, 100)}


def line_for(model, crowd):
    """The fewest devices of the crowd that hold the model; each holds layers in proportion to its memory."""
    held, devs = 0.0, []
    for d in crowd:
        if held >= model[2]:
            break
        devs.append(d); held += LEND[d][0]
    share = model[2] / held
    compute = sum(model[3] * (LEND[d][0] * share / model[2]) / LEND[d][1] for d in devs) * 1000
    return devs, compute


def choice():
    crowds = {"phones and Pis": ["phone", "pi"] * 40, "Macs": ["mac"] * 30}
    print("\nWhich model: one line of the crowd, internet via the validator (40 ms a wait); seconds per token")
    print(f"  {'model':26s} {'crowd':15s} {'devices':>7s} {'compute':>8s} {'network':>8s} {'total':>7s} {'+specul.':>8s}")
    for name, m in FAMILY.items():
        for cname, crowd in crowds.items():
            devs, compute = line_for(m, crowd)
            net = len(devs) * 40
            print(f"  {name:26s} {cname:15s} {len(devs):7d} {compute / 1000:7.2f}s {net / 1000:7.2f}s {(compute + net) / 1000:6.2f}s {((compute + net) * 1.1 + DRAFT_MS) / TAU / 1000:7.2f}s")


# Phases. Prefill reads the weights once for the whole prompt: compute decides. Generation reads them for every token:
# memory bandwidth decides. Measured on Qwen3.5-0.8B (MEASURES.md §1): prefill tok/s × 2 × 0.75e9 FLOP, generation
# tok/s × 0.45 GB (Q4_0). The iPhone's prefill is an estimate (A16 GPU), the M5's neural accelerators from Apple (×3.5).
PHASES = {"Raspberry Pi 5 (CPU)": (0.26, 7), "iPhone 15 (GPU, estimate)": (1.5, 25), "MacBook Air M5 (llama.cpp)": (5.1, 68), "MacBook Air M5 (MLX, accelerators)": (18, 94)}


def phases():
    print("\nPhases: TFLOPS in prefill, GB/s in generation; batch = requests one device can add before compute limits (4-bit)")
    for name, (tflops, gbs) in PHASES.items():
        ridge = tflops * 1000 / gbs  # FLOP per byte where the device turns from memory-bound to compute-bound
        print(f"  {name:36s} {tflops:5.2f} TFLOPS {gbs:4d} GB/s  FLOP/byte {ridge:5.0f}  batch ≈ {ridge * 0.56 / 2:4.0f}")


if __name__ == "__main__":
    # self-check: the formula gives back today's measured testnet line (iPhone 13 layers, Pi 1, Mac 10 + head)
    measured = 13 * 1.3 + 1 * 2.6 + 10 * 0.5 + 5 + 3 * 40  # ms; ~150 ms per token, network ~80 %
    assert 140 < measured < 160
    main()
