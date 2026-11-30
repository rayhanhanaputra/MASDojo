"""Seeded challenge generator for 002 — Lab Setup Check.

The healthcheck prints a per-learner readiness token (base64). The decoded value
never appears in the served file, and differs per learner, so it can't be shared.
"""

from __future__ import annotations

import base64
import random
from typing import Any


def generate(seed: str) -> dict[str, Any]:
    rng = random.Random(seed)
    token = "MASDOJO{l4b_r34dy_" + "".join(rng.choice("0123456789abcdef") for _ in range(12)) + "}"
    b64 = base64.b64encode(token.encode()).decode()
    log = (
        "MASDojo lab doctor — environment readiness check\n"
        "==================================================\n"
        "[check] adb server ................. ok   (emulator-5554   device)\n"
        "[check] frida-server ............... ok   (16.x listening on 127.0.0.1:27042)\n"
        "[check] jadx / apktool on PATH ..... ok\n"
        "[check] proxy route ................ ok   (mitmproxy CA trusted; 10.0.2.2:8080 reachable)\n"
        "[check] target install ............. ok   (org.masdojo.vaultbank installed)\n"
        "\n"
        "All checks green. Your lab is ready.\n"
        "\n"
        f"readiness token (base64): {b64}\n"
        "\n"
        "(decode the token above and submit the decoded value to confirm your setup.)\n"
    )
    return {"answer": token, "files": {"setup_check.log": log}}
