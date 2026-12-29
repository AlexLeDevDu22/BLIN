"""What the pilot and the machines of a mission say to each other: JSON over HTTP, signed both ways with the code of the mission. The code itself
never travels: whoever only sees the messages can neither give an order nor join."""

import hmac
import json
import secrets
import socket
import time
import urllib.request

SITE = "https://blin.garinio.com/mission"  # leads to the pilot, wherever it is (site/Caddyfile)
PORT = 8790  # of the pilot
LATE_S = 900  # clocks of a school may differ


DOOR = "trycloudflare.com"


def find_tunnels(ask=socket.getaddrinfo):
    """The name of a new tunnel is only known everywhere after a while, and who asks too early is told for minutes that it does not exist. But all of
    them are behind the same doors: from now on, this program goes there without asking for the name."""
    socket.getaddrinfo = lambda host, *a, **kw: ask(DOOR if str(host).endswith("." + DOOR) else host, *a, **kw)


def sign(code: str, way: str, data: bytes) -> str:
    return hmac.new(code.encode(), way.encode() + b"\n" + data, "sha256").hexdigest()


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
