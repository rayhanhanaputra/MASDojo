"""Seeded challenge for 072 — JWT alg:none forgery against the live API.

Your lab handle identifies you to vulnapi; the admin ledger releases a flag
derived from the forged token's `sub` (your handle) and the install's secret
INSTALL_SALT. Forging with someone else's handle yields THEIR flag, not yours.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from typing import Any

# Mirrors vulnapi/app.py (flag_for / orders_for); vulnapi/tests enforce parity.
_PREFIX = {"071": "id0r_cr0ss_us3r", "072": "jwt_n0n3_f0rg3d", "101": "full_ch41n_pwn3d"}


def _handle(seed: str) -> str:
    return "agent-" + hashlib.sha256(f"vulnapi-handle:{seed}".encode()).hexdigest()[:10]


def _flag(task: str, handle: str) -> str:
    key = os.environ.get("INSTALL_SALT", "").encode()
    mac = hmac.new(key, f"vulnapi|{task}|{handle}".encode(), hashlib.sha256).hexdigest()
    return f"FLAG{{{_PREFIX[task]}_{mac[:16]}}}"


def _own_order(handle: str) -> int:
    h = hashlib.sha256(f"orders|{handle}".encode()).hexdigest()
    return 1000 + int(h[:4], 16) % 8000 + 1


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


_SECRET = b"vaultbank-jwt-signing-secret"


def generate(seed: str) -> dict[str, Any]:
    handle = _handle(seed)
    h = _b64u(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    p = _b64u(json.dumps({"sub": handle, "role": "user"}).encode())
    sig = _b64u(hmac.new(_SECRET, f"{h}.{p}".encode(), hashlib.sha256).digest())
    jwt_txt = (
        "# A normal session token issued by the live API at http://localhost:8091\n"
        f'#   POST /login  {{"username":"{handle}","password":"x"}}  -> access_token below.\n'
        "# Decode it (jwt.io / base64) to see the structure:\n"
        f"{h}.{p}.{sig}\n"
        '#   header  = {"alg":"HS256","typ":"JWT"}\n'
        f'#   payload = {{"sub":"{handle}","role":"user"}}   <-- role=user, so /admin is 403\n'
        "#\n# The server's verifier trusts the header 'alg'. What happens if alg is \"none\"?\n"
    )
    # The app signs in to the staging API as this learner: plant the handle.
    device = {"files": [{"path": "/data/data/{pkg}/files/lab/api_handle", "content": handle}]}
    return {"answer": _flag("072", handle), "files": {"jwt.txt": jwt_txt}, "device": device}
