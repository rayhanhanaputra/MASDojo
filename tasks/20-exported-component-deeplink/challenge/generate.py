"""Seeded challenge generator for 081 — Exported activity / deep-link abuse.

VaultBank's AdminActivity is exported with a `vaultbank://admin` deep link and
no auth check. The lab plants this learner's flag into the app sandbox
(files/lab/admin_flag, read by LabData), so the learner must find the exported
component in the manifest and launch the screen directly, skipping login, to
see their value. Seeded per learner; the flag in the public APK is a fallback
that solves no one's task.
"""

from __future__ import annotations

import random
from typing import Any


def generate(seed: str) -> dict[str, Any]:
    rng = random.Random(seed)
    flag = "FLAG{exp0rt3d_r34ch3d_" + "".join(rng.choice("0123456789abcdef") for _ in range(6)) + "}"
    return {
        "answer": flag,
        "files": {},
        "device": {"files": [{"path": "/data/data/{pkg}/files/lab/admin_flag", "content": flag + "\n"}]},
    }
