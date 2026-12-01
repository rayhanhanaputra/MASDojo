"""Seeded challenge generator for 084 — Confused-deputy privilege re-delegation.

VaultBank's GrantReceiver is exported with NO permission and no caller check.
Its onReceive() performs a PRIVILEGED action — minting an elevation grant — for
whoever sends the ELEVATE intent, and hands the grant back as the ordered
broadcast's result data: a userland confused deputy. The lab plants this
learner's grant into the app sandbox (files/lab/grant, read by LabData), so the
learner must find the unguarded receiver in the manifest and invoke it from the
shell as a low-privileged caller to obtain their grant. Seeded per learner.
"""

from __future__ import annotations

import random
from typing import Any


def generate(seed: str) -> dict[str, Any]:
    rng = random.Random(seed)
    grant = "FLAG{c0nfus3d_d3puty_" + \
        "".join(rng.choice("0123456789abcdef") for _ in range(6)) + "}"
    return {
        "answer": grant,
        "files": {},
        "device": {"files": [{"path": "/data/data/{pkg}/files/lab/grant", "content": grant + "\n"}]},
    }
