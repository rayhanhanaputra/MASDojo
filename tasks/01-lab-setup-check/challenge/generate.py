"""Seeded challenge generator for 002 — Lab Setup Check.

The readiness token travels through the lab itself: on launch the device sends a
"lab doctor" readiness probe to a stand-in host (health.masdojo.test) through the
intercepting proxy, carrying the per-learner token base64-encoded in a header
(`device.traffic`), and logs a breadcrumb saying where it went (`device.logcat`).
So the learner only gets the token if adb, the device and the proxy all work.
The decoded value never appears anywhere, and differs per learner.
"""

from __future__ import annotations

import base64
import random
from typing import Any


def generate(seed: str) -> dict[str, Any]:
    rng = random.Random(seed)
    token = "MASDOJO{l4b_r34dy_" + "".join(rng.choice("0123456789abcdef") for _ in range(12)) + "}"
    b64 = base64.b64encode(token.encode()).decode()
    probe = (
        "GET /v1/ready?probe=lab-doctor HTTP/1.1\n"
        "Host: health.masdojo.test\n"
        "User-Agent: masdojo-lab-doctor/1.0 (Android 14)\n"
        "Accept: application/json\n"
        f"X-Readiness-Token: {b64}\n"
        "\n"
    )
    return {
        "answer": token,
        "files": {},
        "device": {
            "logcat": [
                {"tag": "MASDojo-Doctor", "prio": "I", "msg": "adb ok, root shell ok, target app installed"},
                {"tag": "MASDojo-Doctor", "prio": "I",
                 "msg": "readiness probe sent to http://health.masdojo.test/v1/ready via the lab proxy "
                        "(token in the X-Readiness-Token header, base64)"},
            ],
            "traffic": [
                {"raw": probe, "response": {"status": 200, "body": {"status": "ready", "checks": "green"}}},
            ],
        },
    }
