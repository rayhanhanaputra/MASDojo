"""Seeded challenge generator for 051 — Cleartext traffic leak.

VaultBank's startup traffic is replayed from the lab device through the lab
proxy (`device.traffic`). Most requests go over HTTPS (they show up as CONNECT
tunnels); one — the login — goes over plain HTTP, and its credential is
base64-encoded in the body. The learner must spot the cleartext request in the
proxy history among the TLS ones (that's the vulnerability) and decode the
credential. The plaintext credential never appears on the wire. Seeded per
learner.
"""

from __future__ import annotations

import base64
import random
from typing import Any

_API = "api.vaultbank.example"
_TLS = f"CONNECT {_API}:443 HTTP/1.1\nHost: {_API}:443\n\n"


def generate(seed: str) -> dict[str, Any]:
    rng = random.Random(seed)
    user = rng.choice(["alice", "bob", "carol", "dave", "erin"])
    cred = "cred_" + "".join(rng.choice("0123456789abcdef") for _ in range(20))
    b64 = base64.b64encode(cred.encode()).decode()

    traffic: list[Any] = [
        _TLS,  # GET /v1/config over HTTPS: only the tunnel is visible
        # the vulnerability: login over plain HTTP, credential base64 in the body
        {
            "raw": "POST /v1/login HTTP/1.1\n"
            f"Host: {_API}\n"
            "Content-Type: application/json\n"
            "User-Agent: VaultBank/1.4.0 (Android 14)\n\n"
            f'{{"user":"{user}","password":"{b64}"}}',
            "response": {"status": 200, "body": {"ok": True, "user": user, "session_ttl": 3600}},
        },
        _TLS,  # GET /v1/balance over HTTPS
    ]
    rng.shuffle(traffic)
    return {"answer": cred, "files": {}, "device": {"traffic": traffic}}
