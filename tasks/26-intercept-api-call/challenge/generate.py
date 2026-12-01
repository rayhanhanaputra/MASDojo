"""Seeded challenge for 005 — Intercept & Capture the API Call.

Each learner gets an enrollment code. Pulse enrolls with it and the server
issues a device token derived from the code and the install's secret
INSTALL_SALT, which the app then leaks over cleartext HTTP. The token is in no
file and not in the APK: it only exists on the wire, and differs per learner.
`_token()` mirrors backend/server.py and vulnapi/app.py (tested).
"""

from __future__ import annotations

import hashlib
import hmac
import os
from typing import Any


def _token(code: str) -> str:
    key = os.environ.get("INSTALL_SALT", "").encode()
    mac = hmac.new(key, f"pulse|{code}".encode(), hashlib.sha256).hexdigest()
    return f"FLAG{{n3tw0rk_1nt3rc3pt3d_{mac[:16]}}}"


def generate(seed: str) -> dict[str, Any]:
    code = "PULSE-" + hashlib.sha256(f"pulse-enroll:{seed}".encode()).hexdigest()[:10].upper()
    brief = (
        "Your Pulse enrollment code:\n\n"
        f"    {code}\n\n"
        "Install Pulse on your emulator, route it through your intercepting proxy\n"
        "(mitmproxy/Burp), then enroll - type the code in the app, or launch it with:\n\n"
        f"    adb shell am start -n org.masdojo.pulse/.MainActivity --es enroll {code}\n\n"
        "The server issues your device a token and the app phones home with it.\n"
        "Capture that heartbeat and submit the device_token it carries.\n"
    )
    return {
        "answer": _token(code),
        "files": {"enrollment.txt": brief},
        # The runner launches the app enrolled as this learner when grading.
        "launch_extras": {"enroll": code},
    }
