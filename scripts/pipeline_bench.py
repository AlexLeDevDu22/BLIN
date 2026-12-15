"""Start a router and workers on this machine, run generations through each pipeline, print measurements.

Each argument is one pipeline: space-separated workers "engine:a:b" (engine llama, llama-cpu or mlx).
    uv run python scripts/pipeline_bench.py "llama:0:24" "llama:0:12 llama:12:24" "mlx:0:12 llama:12:24"
Workers that dial in from other machines (e.g. through an SSH tunnel) can join with --remote N.
"""

import argparse
import json
import subprocess
import sys
import time

import urllib.error
import urllib.request

PROMPT = "Explain in three sentences why the sky is blue."


def start_worker(spec: str, router: str) -> subprocess.Popen:
    engine, a, b = spec.split(":")
    args = [sys.executable, "-m", "blin.worker", "--router", router, "--layers", f"{a}:{b}", "--name", spec]
    if engine == "mlx":
        args += ["--engine", "mlx"]
    else:
        args += ["--engine", "llama"] + (["--gpu-layers", "0"] if engine == "llama-cpu" else [])
    return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def post(url: str, body: dict) -> dict:
    req = urllib.request.Request(url, json.dumps(body).encode(), {"content-type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=600))


def wait_chain(base: str, n_workers: int, timeout=180) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            st = json.load(urllib.request.urlopen(f"{base}/status"))
            if st["chains"] and len(st["workers"]) >= n_workers:
                return st
        except (urllib.error.URLError, ConnectionError):
            pass
        time.sleep(0.5)
    raise TimeoutError("the workers did not form a complete chain")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pipelines", nargs="+")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--max-tokens", type=int, default=64)
    ap.add_argument("--remote", type=int, default=0, help="workers expected from other machines")
    ap.add_argument("--json", help="write all results here")
    args = ap.parse_args()

    base, ws = f"http://127.0.0.1:{args.port}", f"ws://127.0.0.1:{args.port}/ws"
    router = subprocess.Popen([sys.executable, "-m", "blin.router", "--port", str(args.port)])
    results = []
    try:
        for pipeline in args.pipelines:
            specs = pipeline.split() if pipeline != "-" else []
            workers = [start_worker(s, ws) for s in specs]
            try:
                st = wait_chain(base, len(specs) + args.remote)
                post(f"{base}/v1/generate", {"prompt": "Hi", "max_tokens": 4})  # warm-up
                runs = [post(f"{base}/v1/generate", {"prompt": PROMPT, "max_tokens": args.max_tokens})
                        for _ in range(args.runs)]
                best = max(runs, key=lambda r: r["decode_tok_s"] or 0)
                results.append({"pipeline": pipeline, "status": st, "runs": runs})
                print(f"\n== {pipeline}  ({best['prompt_tokens']} prompt tokens, {best['tokens']} generated)")
                print(f"   decode {best['decode_tok_s']} tok/s, TTFT {best['ttft_ms']} ms, "
                      f"{best['wire_bytes_per_token_per_hop']} B/token/hop")
                for h in best["chain"]:
                    print(f"   [{h['layers'][0]:>2},{h['layers'][1]:>2}) {h['engine']:<22} {h['device']:<32} "
                          f"hop {h['hop_ms']:6.2f} ms = compute {h['compute_ms']:6.2f} + network {h['network_ms']:5.2f}")
                print(f"   text: {best['text'][:120]!r}")
            finally:
                for w in workers:
                    w.terminate()
                for w in workers:
                    w.wait()
                time.sleep(1)
    finally:
        router.terminate()
        router.wait()
    if args.json:
        with open(args.json, "w") as f:
            json.dump(results, f, indent=2)


if __name__ == "__main__":
    main()
