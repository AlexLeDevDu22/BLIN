"""SIMULATION ONLY: adds, changes, unplugs and removes the simulated devices of docker/compose.yml.

The dashboard's controls reach it through the validator (--demo --lab URL). It is the only container
that holds the Docker socket, which amounts to full control of the host's Docker: its port is never
published, and it only ever starts BLIN miners, with the few bounded settings of `Device`.
"""

import asyncio
import http.client
import json
import os
import re
import socket
import subprocess
import sys
import time
from urllib.parse import quote

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

PROJECT = "blin"  # name of the compose project
MAX_DEVICES = 14
CPUS = 1_400_000_000  # as in docker/compose.yml: one engine thread, and some room for the rest
COPIED_ENV = ("BT_NETWORK", "BLIN_NETWORK", "HF_HUB_OFFLINE", "BLIN_SIM_SCALE", "BLIN_IDLE_UNLOAD", "BLIN_ENGINE")


class Device(BaseModel):
    name: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,23}$")
    slow: float = Field(1, ge=1, le=64)  # times 0.7 ms per layer (blin/timing.py)
    like: str | None = Field(None, pattern="^(cpu|gpu)$")  # None: as it was, gpu for a new device
    mem_mib: int = Field(768, ge=384, le=4096)
    rtt_ms: int = Field(10, ge=0, le=500)
    up_mbit: int | None = Field(None, ge=1, le=10000)  # upload speed. None: as it was, 50 for a new device
    cheat: bool = False


class Docker(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(60)
        self.sock.connect("/var/run/docker.sock")


def docker(method: str, path: str, body=None):
    c = Docker("docker")
    try:
        c.request(method, path, json.dumps(body) if body is not None else None, {"content-type": "application/json"})
        r = c.getresponse()
        data = r.read()
    finally:
        c.close()
    if r.status >= 400:
        raise HTTPException(502, f"Docker: {json.loads(data or b'{}').get('message', r.status)}")
    return json.loads(data) if data else None


def describe(box: dict) -> dict | None:
    """The simulated device a container runs, None if it is not one (chain, validator...)."""
    cmd = box["Config"]["Cmd"] or []
    if "blin.miner" not in cmd:
        return None
    arg = lambda flag, default=None: cmd[cmd.index(flag) + 1] if flag in cmd else default
    env = dict(e.split("=", 1) for e in box["Config"]["Env"] if "=" in e)
    return {"name": arg("--label"), "hotkey": arg("--hotkey"), "slow": float(arg("--slow", 1)),
            "like": arg("--like", "gpu"), "up_mbit": int(env.get("UP_MBIT") or 50),
            "mem_mib": box["HostConfig"]["Memory"] >> 20,
            "rtt_ms": int(env.get("RTT_MS") or 0), "cheat": "--cheat" in cmd, "running": box["State"]["Running"],
            "id": box["Id"]}


def devices() -> dict[str, dict]:
    only = quote(json.dumps({"label": [f"com.docker.compose.project={PROJECT}"]}))
    boxes = [docker("GET", f"/containers/{c['Id']}/json") for c in docker("GET", f"/containers/json?all=1&filters={only}")]
    return {d["name"]: d for d in map(describe, boxes) if d}


def container(d: Device, hotkey: str) -> dict:
    """The same container as the x-device services of docker/compose.yml."""
    cmd = ["python", "-m", "blin.miner", "--port", "8770", "--hotkey", hotkey, "--label", d.name, "--slow", f"{d.slow:g}",
           "--like", d.like]
    return {"Image": "blin:dev", "Cmd": cmd + (["--cheat", "90"] if d.cheat else []),
            "Env": [f"{k}={os.environ[k]}" for k in COPIED_ENV if k in os.environ] + [f"RTT_MS={d.rtt_ms}", f"UP_MBIT={d.up_mbit}"],
            # compose's labels: `docker compose stop NAME` and `down --remove-orphans` see it as theirs
            "Labels": {"com.docker.compose.project": PROJECT, "com.docker.compose.service": d.name,
                       "com.docker.compose.container-number": "1", "com.docker.compose.oneoff": "False"},
            "HostConfig": {"Binds": [f"{PROJECT}_localnet:/app/.localnet", f"{PROJECT}_hf:/hf"],
                           "NetworkMode": f"{PROJECT}_default", "CapAdd": ["NET_ADMIN"], "NanoCpus": CPUS,
                           "Memory": d.mem_mib << 20, "MemorySwap": d.mem_mib << 20,
                           "RestartPolicy": {"Name": "no" if d.cheat else "unless-stopped"}}}


def register() -> str:
    """A new identity for a new device, registered on the local chain. Never reused: a ban sticks to it."""
    hotkey = f"lab{time.time_ns()}"
    env = {**os.environ, "BT_WALLET_PATH": "/app/.localnet/wallets"}
    subprocess.run(["btcli", "wallet", "new-hotkey", "-w", "miner", "-H", hotkey, "-q"], env=env, check=True,
                   capture_output=True)
    netuid = open("/app/.localnet/netuid").read().strip()
    for _ in range(10):  # a proof goes stale after a few fast blocks: retry
        r = subprocess.run([sys.executable, "scripts/pow_register.py", netuid, "miner", hotkey], env=env,
                           capture_output=True, text=True)
        if r.returncode == 0:
            return hotkey
        time.sleep(1)
    raise HTTPException(502, f"the chain refused the registration: {r.stderr.strip()[-200:]}")


app = FastAPI(title="BLIN simulation lab")
lock = asyncio.Lock()  # one change at a time


@app.get("/devices")
def listing():
    return [{k: v for k, v in d.items() if k not in ("id", "hotkey")} for d in devices().values()]


def put(d: Device):
    now = devices()
    old = now.get(d.name)
    if not old and len(now) >= MAX_DEVICES:
        raise HTTPException(409, f"{MAX_DEVICES} devices at most on one computer: remove one first")
    if not old and d.name in ("chain", "model", "setup", "validator", "lab"):
        raise HTTPException(409, f"{d.name} is already part of the simulation: pick another name")
    d.like, d.up_mbit = d.like or (old["like"] if old else "gpu"), d.up_mbit or (old["up_mbit"] if old else 50)
    hotkey = old["hotkey"] if old else register()
    if old:
        docker("DELETE", f"/containers/{old['id']}?force=1")
    box = docker("POST", f"/containers/create?name={PROJECT}-{d.name}-1", container(d, hotkey))
    docker("POST", f"/containers/{box['Id']}/start")


def act(name: str, action: str):
    d = devices().get(name)
    if not d:
        raise HTTPException(404, f"no simulated device is called {name}")
    method, path = {"unplug": ("POST", "/stop?t=0"), "plug": ("POST", "/start"), "remove": ("DELETE", "?force=1")}[action]
    docker(method, f"/containers/{d['id']}{path}")


@app.post("/devices")
async def add_or_change(d: Device):
    async with lock:
        await asyncio.to_thread(put, d)
    return {"ok": True}


@app.post("/devices/{name}/{action}")
async def switch(name: str, action: str):
    if action not in ("unplug", "plug", "remove") or not re.fullmatch(r"[a-z0-9-]{1,24}", name):
        raise HTTPException(404, "unknown action")
    async with lock:
        await asyncio.to_thread(act, name, action)
    return {"ok": True}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8766, log_level="warning")
