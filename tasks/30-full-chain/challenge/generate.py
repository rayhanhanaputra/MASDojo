"""Seeded challenge for 101 — the capstone (live API /admin/vault).

The vault releases a flag derived from the admin caller's `sub` (your lab
handle) and the install's secret INSTALL_SALT: per learner, in no file.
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
    brief = (
        "# Engagement briefing - VaultBank capstone\n\n"
        "Target: the VaultBank Android app + its live backend at http://localhost:8091.\n\n"
        f"Your lab handle (log in to the API with it): `{handle}`\n\n"
        "Your goal: reach the **master vault** (`GET /admin/vault`) and recover the flag\n"
        "it holds. It is released only to an admin caller - there is no file with the\n"
        "answer, and it is unique to your handle. Put the course together:\n\n"
        "- Reconnaissance & RE of the app (Modules 0–1).\n"
        "- Local storage / crypto to recover cached secrets (Modules 2–3).\n"
        "- Network interception & pinning bypass to see the API (Modules 5–6).\n"
        "- Auth abuse against the live API (Module 7): IDOR to enumerate, and - the final\n"
        "  step - forge an **alg:none** admin token (as your handle) to reach `/admin/vault`.\n\n"
        "No walkthrough is provided. Chain what you've learned.\n"
    )
    # The app signs in to the staging API as this learner: plant the handle.
    device = {"files": [{"path": "/data/data/{pkg}/files/lab/api_handle", "content": handle}]}
    return {"answer": _flag("101", handle), "files": {"briefing.md": brief}, "device": device}
