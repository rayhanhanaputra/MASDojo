"""Bundled mock backend for task 005 (the Pulse API).

A dependency-free HTTP server (stdlib only) the runner starts during the
interaction window, so the app's requests complete while mitmproxy records them.

  POST /api/v1/enroll     code=<enrollment code>  -> {"device_token": "..."}
  POST /api/v1/telemetry  device_id=..&device_token=..  -> {"status": "accepted"}

The device token is derived server-side from the enrollment code and the
install's secret INSTALL_SALT, so it is per learner and in no file or APK.
`pulse_token()` must match vulnapi/app.py and challenge/generate.py (tested).

    python server.py            # listens on 0.0.0.0:8090 (override with MOCK_BACKEND_PORT)
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

PORT = int(os.environ.get("MOCK_BACKEND_PORT", "8090"))


def pulse_token(code: str, salt: str | None = None) -> str:
    key = (os.environ.get("INSTALL_SALT", "") if salt is None else salt).encode()
    mac = hmac.new(key, f"pulse|{code}".encode(), hashlib.sha256).hexdigest()
    return f"FLAG{{n3tw0rk_1nt3rc3pt3d_{mac[:16]}}}"


class Handler(BaseHTTPRequestHandler):
    def _json(self, code: int, obj: dict) -> None:
        payload = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self) -> None:  # noqa: N802 - stdlib naming
        length = int(self.headers.get("Content-Length", 0) or 0)
        form = parse_qs(self.rfile.read(length).decode(errors="replace"))
        if self.path.startswith("/api/v1/enroll"):
            code = (form.get("code") or [""])[0].strip()
            if not code:
                return self._json(400, {"error": "missing enrollment code"})
            return self._json(200, {"device_token": pulse_token(code)})
        return self._json(200, {"status": "accepted"})

    def do_GET(self) -> None:  # noqa: N802
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *args) -> None:  # silence default stderr logging
        return


def main() -> None:
    try:
        server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    except OSError as exc:
        # Port already served (e.g. vulnapi publishes the Pulse API on 8090 in
        # the local stack): that server speaks the same API, so just step aside.
        print(f"[mock-backend] :{PORT} unavailable ({exc}); using the existing server", flush=True)
        sys.exit(0)
    print(f"[mock-backend] listening on :{PORT}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
