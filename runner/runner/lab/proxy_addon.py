"""mitmproxy addon behind the lab's built-in intercepting proxy ("Burp" tab).

Loaded by `mitmdump -s` (see agent.LabProxy). For every request that crosses the
device's proxy it records a flow into Redis for the browser's HTTP history, can
hold it for the learner to edit/forward/drop (intercept), and routes it:

  * 10.0.2.2 (the emulator's alias for the host) -> 127.0.0.1 on the host, so
    the device reaches the same services the learner does (vulnapi, Pulse API).
  * hosts under the reserved example/test/invalid TLDs never leave the laptop:
    a local sinkhole answers them (the scenario's "internet").

HTTPS to the scenario's hosts (the sinkhole TLDs) is decrypted with the lab CA
the agent installs on the device, exactly like Burp: an app that pins its
certificate opens the TLS connection and drops it without sending a request,
which is recorded as a rejected connection. Everything else over TLS is passed
through untouched and recorded as a tunnel.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time

import redis
from mitmproxy import ctx, http

from runner.lab import keys

BODY_CAP = 64 * 1024
SINK_SUFFIXES = (".example", ".test", ".invalid", ".example.com", ".example.net", ".example.org")
# The scenario's real backend (vulnapi). It keeps a name in the story rather than
# a bare 10.0.2.2:8091; the proxy forwards it to the host's publish port. The API
# itself is reached through the device (app, Repeater, scripted traffic), never
# in a way that needs DNS, so no resolver is involved.
API_HOST = "api-staging.vaultbank.example"
API_HOST_PORT = 8091
HOLD_TIMEOUT_SEC = 300
# The vault API the pinned client calls (task 24); the sinkhole's answer.
APP_ROUTES = {
    ("GET", "api.vaultbank.example", "/v1/vault/status"): {
        "vault": "online",
        "branch": "staging",
        "note": "you are reading the pinned API's traffic",
    },
}
# Android's own background chatter (Play services, RCS, ...): passed through but
# not recorded, so the history shows the target app, not the OS.
NOISE = re.compile(
    r"(^|\.)(googleapis\.com|google\.com|gstatic\.com|gvt\d\.com|googleusercontent\.com|"
    r"ggpht\.com|doubleclick\.net|android\.com|googlesyndication\.com|youtube\.com|"
    r"googlevideo\.com|app-measurement\.com|crashlytics\.com|firebaseio\.com)$"
)

_r = redis.Redis.from_url(os.environ.get("REDIS_URL", "redis://localhost:6379/0"), decode_responses=True)


def _text(raw: bytes | None) -> tuple[str, bool]:
    if not raw:
        return "", False
    cut = raw[:BODY_CAP]
    try:
        return cut.decode("utf-8"), len(raw) > BODY_CAP
    except UnicodeDecodeError:
        return f"<{len(raw)} bytes of binary data>", len(raw) > BODY_CAP


# Which device's history this proxy serves (the port is the device's slot), so
# three phones keep three separate histories.
SLOT = os.environ.get("LAB_SLOT", "")


def _record(fid: int, doc: dict) -> None:
    # Guarded: a proxy whose Redis hiccuped must not lose the whole flow.
    try:
        key = keys.flows_key(SLOT)
        with open("/tmp/flowsdebug.log", "a") as fh:
            fh.write(f"record fid={fid} key={key}\n")
        _r.hset(key, str(fid), json.dumps(doc))
    except Exception as exc:  # noqa: BLE001
        ctx.log.warning(f"flow record failed ({SLOT or 'no-slot'}): {exc}")


def _new_id() -> int:
    fid = int(_r.incr(keys.FLOW_SEQ))
    try:
        _r.rpush(keys.flow_ids_key(SLOT), fid)
        # Keep the history bounded.
        while _r.llen(keys.flow_ids_key(SLOT)) > keys.MAX_FLOWS:
            old = _r.lpop(keys.flow_ids_key(SLOT))
            if old:
                _r.hdel(keys.flows_key(SLOT), old)
    except Exception as exc:  # noqa: BLE001
        ctx.log.warning(f"flow list failed ({SLOT or 'no-slot'}): {exc}")
    return fid


def _req_doc(flow: http.HTTPFlow, fid: int, source: str = "device") -> dict:
    req = flow.request
    body, trunc = _text(req.raw_content)
    return {
        "id": fid,
        "ts": time.time(),
        "source": source,
        "method": req.method,
        "scheme": req.scheme,
        "host": req.pretty_host,
        "port": req.port,
        "path": req.path,
        "http_version": req.http_version,
        "req_headers": [[k, v] for k, v in req.headers.items(multi=True)],
        "req_body": body,
        "req_truncated": trunc,
        "state": "pending",
    }


def parse_raw_request(raw: str) -> tuple[str, str, str, list[tuple[str, str]], bytes]:
    """'GET /p HTTP/1.1\\r\\nH: v\\r\\n\\r\\nbody' -> (method, path, version, headers, body)."""
    raw = raw.replace("\r\n", "\n")
    head, _, body = raw.partition("\n\n")
    lines = head.split("\n")
    parts = lines[0].split(" ")
    if len(parts) < 2:
        raise ValueError("first line must be: METHOD /path HTTP/1.1")
    method, path = parts[0].upper(), parts[1]
    version = parts[2] if len(parts) > 2 else "HTTP/1.1"
    headers = []
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers.append((k.strip(), v.strip()))
    return method, path, version, headers, body.encode()


class LabProxy:
    def load(self, loader) -> None:  # noqa: ANN001
        ctx.log.info("masdojo lab proxy addon loaded")

    # TLS tunnels (passed through): record them so the learner sees the app
    # *is* talking, just not in the clear.
    def __init__(self) -> None:
        # Decrypted TLS connections to scenario hosts: client connection id ->
        # (host, port, saw a request).
        self._tls: dict[str, dict] = {}

    def http_connect(self, flow: http.HTTPFlow) -> None:
        if NOISE.search(flow.request.pretty_host):
            return
        # The scenario's own background HTTPS (scripted CONNECTs that never
        # start TLS) is shown as the tunnel it stands for, not as a rejection.
        scripted = "X-MASDojo-Scripted" in flow.request.headers
        if flow.request.pretty_host.endswith(SINK_SUFFIXES) and not scripted:
            # Decrypted (not in ignore_hosts): the requests inside are recorded
            # one by one; if none comes, client_disconnected records why.
            self._tls[flow.client_conn.id] = {
                "host": flow.request.pretty_host, "port": flow.request.port, "seen": False, "flow": flow,
            }
            return
        fid = _new_id()
        doc = _req_doc(flow, fid)
        if scripted:
            del flow.request.headers["X-MASDojo-Scripted"]
            doc = _req_doc(flow, fid)
        doc.update(state="tunnel", status=200, reason="Connection established (TLS, not decrypted)")
        _record(fid, doc)

    def tls_failed_client(self, data) -> None:  # noqa: ANN001
        """The app refused the lab CA during the handshake."""
        info = self._tls.pop(data.context.client.id, None)
        if info:
            self._rejected(info, "TLS handshake failed: the app does not trust the proxy's certificate")

    def client_disconnected(self, client) -> None:  # noqa: ANN001
        info = self._tls.pop(client.id, None)
        if info and not info["seen"]:
            self._rejected(
                info,
                "TLS completed, then the app closed the connection without sending a request "
                "(it rejected the certificate after the handshake: certificate pinning)",
            )

    def _rejected(self, info: dict, why: str) -> None:
        fid = _new_id()
        doc = _req_doc(info["flow"], fid)
        doc.update(state="error", error=why, reason="Rejected by the app")
        _record(fid, doc)

    async def request(self, flow: http.HTTPFlow) -> None:
        if flow.request.method == "CONNECT":
            return
        if flow.client_conn.id in self._tls:
            self._tls[flow.client_conn.id]["seen"] = True
        if NOISE.search(flow.request.pretty_host) and "X-MASDojo-Source" not in flow.request.headers:
            return
        with open("/tmp/flowsdebug.log", "a") as fh:
            fh.write(f"request {flow.request.method} {flow.request.pretty_host} slot={SLOT!r}\n")
        fid = flow.metadata.get("lab_id")
        if fid is None:
            fid = _new_id()
            flow.metadata["lab_id"] = fid
        # Scripted app traffic (agent._emit_traffic) is tagged so only it gets
        # the task's canned responses; the learner's own taps get a generic one.
        flow.metadata["scripted"] = "X-MASDojo-Scripted" in flow.request.headers
        if flow.metadata["scripted"]:
            del flow.request.headers["X-MASDojo-Scripted"]
        source = flow.request.headers.get("X-MASDojo-Source", "device")
        if "X-MASDojo-Source" in flow.request.headers:
            del flow.request.headers["X-MASDojo-Source"]
        doc = _req_doc(flow, fid, source)
        flow.metadata["lab_t0"] = time.time()

        if source == "device" and _r.get(keys.intercept_key(SLOT)) == "1":
            doc["state"] = "intercepted"
            _record(fid, doc)
            _r.sadd(keys.pending_key(SLOT), fid)
            decision = await self._await_decision(fid)
            _r.srem(keys.pending_key(SLOT), fid)
            if decision.get("action") == "drop":
                doc["state"] = "dropped"
                _record(fid, doc)
                flow.kill()
                return
            if decision.get("raw"):
                try:
                    self._apply_edit(flow, decision["raw"])
                    doc = _req_doc(flow, fid, source)
                    doc["edited"] = True
                except ValueError as exc:
                    doc["edit_error"] = str(exc)
            doc["state"] = "pending"
            doc["held"] = True
        _record(fid, doc)
        flow.metadata["lab_doc"] = doc
        self._route(flow)

    async def _await_decision(self, fid: int) -> dict:
        deadline = time.time() + HOLD_TIMEOUT_SEC
        key = keys.DECISION.format(id=fid)
        while time.time() < deadline:
            raw = _r.lpop(key)
            if raw:
                try:
                    return json.loads(raw)
                except ValueError:
                    return {"action": "forward"}
            if _r.get(keys.intercept_key(SLOT)) != "1":
                return {"action": "forward"}  # intercept switched off: release
            await asyncio.sleep(0.15)
        return {"action": "forward"}

    @staticmethod
    def _apply_edit(flow: http.HTTPFlow, raw: str) -> None:
        method, path, _version, headers, body = parse_raw_request(raw)
        req = flow.request
        req.method = method
        req.path = path
        req.headers.clear()
        for k, v in headers:
            req.headers.add(k, v)
        req.content = body
        if body or "content-length" in req.headers:
            req.headers["content-length"] = str(len(body))

    @staticmethod
    def _route(flow: http.HTTPFlow) -> None:
        req = flow.request
        host = req.pretty_host
        if host == "10.0.2.2" or host == API_HOST:
            host_header = req.headers.get("host")
            req.port = API_HOST_PORT if host == API_HOST else req.port
            req.host = "127.0.0.1"
            if host_header:
                req.headers["host"] = host_header
        elif host.endswith(SINK_SUFFIXES):
            # The scenario's stand-in servers: a response the task registered for
            # this endpoint, else a generic 200.
            path = req.path.split("?", 1)[0]
            canned = _r.hget(keys.SINK, f"{req.method} {host}{path}") if flow.metadata.get("scripted") else None
            status, body, headers = 200, json.dumps({"ok": True}), {"Content-Type": "application/json"}
            if (req.method, host, path) in APP_ROUTES:
                body = json.dumps(APP_ROUTES[(req.method, host, path)])
            if canned:
                c = json.loads(canned)
                status = int(c.get("status", 200))
                body = c.get("body", "")
                if not isinstance(body, str):
                    body = json.dumps(body)
                headers = dict(c.get("headers") or {"Content-Type": "application/json"})
            headers["Server"] = "masdojo-sinkhole"
            flow.response = http.Response.make(status, body.encode(), headers)

    def response(self, flow: http.HTTPFlow) -> None:
        self._finish(flow)

    def error(self, flow: http.HTTPFlow) -> None:
        self._finish(flow, error=str(flow.error) if flow.error else "error")

    def _finish(self, flow: http.HTTPFlow, error: str | None = None) -> None:
        fid = flow.metadata.get("lab_id")
        doc = flow.metadata.get("lab_doc")
        if fid is None or doc is None:
            return
        if flow.response is not None:
            resp = flow.response
            body, trunc = _text(resp.raw_content)
            doc.update(
                status=resp.status_code,
                reason=resp.reason,
                resp_headers=[[k, v] for k, v in resp.headers.items(multi=True)],
                resp_body=body,
                resp_truncated=trunc,
                size=len(resp.raw_content or b""),
            )
        if error:
            doc["error"] = error
        doc["state"] = "error" if error and flow.response is None else "done"
        doc["duration_ms"] = int((time.time() - flow.metadata.get("lab_t0", time.time())) * 1000)
        _record(fid, doc)


addons = [LabProxy()]
