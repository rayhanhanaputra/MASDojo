"""Seeded challenge for 071 — IDOR on the live API (vulnapi).

Each learner gets their own lab handle; vulnapi derives their order namespace and
the victim order's flag from that handle and the install's secret INSTALL_SALT.
So the flag only comes from actually exploiting the live API as yourself — it is
in no file, differs per learner, and can't be computed from the public source.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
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



def generate(seed: str) -> dict[str, Any]:
    handle = _handle(seed)
    own = _own_order(handle)
    capture = (
        "# Captured from VaultBank's app through your proxy. The live API runs at\n"
        "# http://localhost:8091 (the bundled vulnapi). Your lab handle (log in with it):\n"
        f"#\n#   {handle}\n#\n"
        f'#   POST http://localhost:8091/login   {{"username":"{handle}","password":"x"}}\n'
        '#     -> {"access_token":"<token>"}\n'
        "#\n# Then the app fetches YOUR order:\n#\n"
        f"GET http://localhost:8091/orders/{own} HTTP/1.1\n"
        "Authorization: Bearer <token>\n"
        f'    -> {{"id":{own},"owner":"{handle}","item":"Notebook",...}}   # mundane, your own\n'
        "\n# The order id is a direct object reference and the server never checks\n"
        "# that an order belongs to the caller. Someone else's order is close by...\n"
    )
    return {"answer": _flag("071", handle), "files": {"capture.txt": capture}}
