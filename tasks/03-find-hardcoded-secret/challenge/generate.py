"""Seeded challenge for 001 — Find the Hardcoded API Secret.

Each learner gets their own copy of the app (MASDojo-yours.apk, written into
their lab workspace) in which the hardcoded API key is unique to them; the
platform patches it into the dex when the copy is built. The key is in no text
file, and a key decompiled from anyone else's copy (or from the shared
MASDojo.apk / the public repo) never passes.
"""

from __future__ import annotations

import random
from typing import Any

# The key compiled into apps/vaultbank (BuildConfig.API_KEY); replaced per learner.
SHIPPED_KEY = "msd_live_sk_8f3c1d77a94b42e0b6c5e9f0a1d2c3b4"


def generate(seed: str) -> dict[str, Any]:
    rng = random.Random(seed)
    key = "msd_live_sk_" + "".join(rng.choice("0123456789abcdef") for _ in range(32))
    note = (
        "Your target for this task is MASDojo-yours.apk (in this workspace): your\n"
        "own copy of VaultBank, with an API key that is unique to you. Decompile THAT\n"
        "file (jadx / apktool). The VaultBank installed on the lab device is the\n"
        "shared build: pull it to compare, but its key (and anyone else's) will not\n"
        "pass.\n\n"
        "MASDojo-yours.apk is for static analysis only (it is not re-signed).\n"
    )
    return {
        "answer": key,
        "files": {"README-your-target.txt": note},
        "apk": {"replace": {SHIPPED_KEY: key}},
    }
