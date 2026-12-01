"""Seeded challenge generator for 083 — Leaky content provider.

VaultBank's VaultProvider is exported with no read permission. The lab plants
this learner's secret row into the app sandbox (files/lab/provider_row, served
as row 3 of content://org.masdojo.vaultbank.provider/accounts) — stored
base64-encoded, so a raw `content query` shows an opaque blob, not the flag.
The learner must find the exported provider, query it, and base64-decode the
value it returns. Seeded per learner.
"""

from __future__ import annotations

import base64
import random
from typing import Any


def generate(seed: str) -> dict[str, Any]:
    rng = random.Random(seed)
    flag = "FLAG{c0nt3nt_pr0v1d3r_l34k_" + "".join(rng.choice("0123456789abcdef") for _ in range(6)) + "}"
    b64 = base64.b64encode(flag.encode()).decode()
    return {
        "answer": flag,
        "files": {},
        "device": {"files": [{"path": "/data/data/{pkg}/files/lab/provider_row", "content": b64 + "\n"}]},
    }
