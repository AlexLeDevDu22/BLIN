"""What the pilot and the machines of a mission say to each other: JSON over HTTP, signed both ways with the code of the mission. The code itself
never travels: whoever only sees the messages can neither give an order nor join."""

import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.request

SITE = os.environ.get("BLIN_MEET", "https://blin.garinio.com/m")  # where the pilot writes its address, and the machines read it
PORT = 8790  # of the pilot
LATE_S = 900  # clocks of a school may differ


def sign(code: str, way: str, data: bytes) -> str:
    return hmac.new(code.encode(), way.encode() + b"\n" + data, "sha256").hexdigest()


def meeting(code: str) -> str:
    """The name of the file that holds the pilot's address: found by those who know the code."""
    return hashlib.sha256(b"meet " + code.encode()).hexdigest()[:24] + ".json"


def look_up(code: str) -> list[str]:
    """The addresses that the pilot wrote, if it is there."""
    req = urllib.request.Request(f"{SITE}/{meeting(code)}", headers={"User-Agent": "BLIN", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=10) as r:
        d = json.load(r)
    if not hmac.compare_digest(d["sign"], sign(code, "at", json.dumps(d["at"]).encode())):
        raise PermissionError("this address was not written by our pilot")
    return d["at"]


def post(url: str, code: str, body: dict, timeout: float = 15) -> dict:
    """Tells the pilot something, and returns its answer."""
    nonce = secrets.token_hex(8)
    data = json.dumps(body | {"t": time.time(), "nonce": nonce}).encode()
    req = urllib.request.Request(f"{url}/machine", data, {"User-Agent": "BLIN", "Content-Type": "application/json", "X-Blin": sign(code, "ask", data)})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        said = r.read()
        if not hmac.compare_digest(r.headers.get("X-Blin", ""), sign(code, nonce, said)):
            raise PermissionError("this is not our pilot")
    return json.loads(said)


def heard(code: str, data: bytes, signature: str) -> dict:
    """A message of a machine, once it is sure that it comes from one of ours."""
    if not hmac.compare_digest(signature, sign(code, "ask", data)):
        raise PermissionError("not signed with the code of the mission")
    d = json.loads(data)
    if abs(time.time() - d["t"]) > LATE_S:
        raise PermissionError("an old message, or a clock that is wrong")
    return d
