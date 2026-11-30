"""Network capture for network_assert graders.

The runner proxies the emulator's traffic through mitmproxy (run in dump mode,
writing a flow file). After the interaction window we parse the flow file into
lightweight `Flow` records the grader can assert against. We rely on mitmproxy's
`io.FlowReader`; no live addon code runs inside the grader.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from loguru import logger


@dataclass
class Flow:
    method: str
    url: str
    host: str
    path: str
    request_headers: dict[str, str] = field(default_factory=dict)
    request_body: str = ""
    status_code: int | None = None
    response_body: str = ""
    query: dict[str, list[str]] = field(default_factory=dict)


class NetworkCapture:
    """Parsed mitmproxy flows, with convenience matchers for graders."""

    def __init__(self, flows: list[Flow]) -> None:
        self.flows = flows

    def __len__(self) -> int:
        return len(self.flows)

    def to(self, path_substring: str) -> list[Flow]:
        return [f for f in self.flows if path_substring in f.path]

    def any_request(self, predicate) -> bool:
        return any(predicate(f) for f in self.flows)

    def with_header(self, name: str, value_substring: str = "") -> list[Flow]:
        name_l = name.lower()
        out = []
        for f in self.flows:
            for k, v in f.request_headers.items():
                if k.lower() == name_l and value_substring in v:
                    out.append(f)
                    break
        return out

    @classmethod
    def from_flow_file(cls, flow_path: Path) -> "NetworkCapture":
        """Parse a mitmproxy flow dump into Flow records."""
        flows: list[Flow] = []
        if not flow_path.is_file() or flow_path.stat().st_size == 0:
            return cls(flows)
        try:
            from mitmproxy import io as mio
        except Exception as exc:  # pragma: no cover - env without mitmproxy
            logger.error("mitmproxy not available to parse flows: {}", exc)
            return cls(flows)

        with flow_path.open("rb") as fh:
            reader = mio.FlowReader(fh)
            for flow in reader.stream():
                if getattr(flow, "request", None) is None:
                    continue
                req = flow.request
                parsed = urlparse(req.pretty_url)
                resp = getattr(flow, "response", None)
                flows.append(
                    Flow(
                        method=req.method,
                        url=req.pretty_url,
                        host=req.host,
                        path=parsed.path,
                        request_headers={k: v for k, v in req.headers.items()},
                        request_body=_safe_text(req.get_text(strict=False)),
                        status_code=resp.status_code if resp else None,
                        response_body=_safe_text(resp.get_text(strict=False)) if resp else "",
                        query=parse_qs(parsed.query),
                    )
                )
        logger.info("parsed {} flow(s) from {}", len(flows), flow_path)
        return cls(flows)


def _safe_text(value: Any) -> str:
    return value if isinstance(value, str) else ""


class MitmProxyRecorder:
    """Run `mitmdump` for the duration of an interaction, writing a flow file."""

    def __init__(self, port: int, flow_path: Path, mitmdump_bin: str = "mitmdump") -> None:
        self._port = port
        self._flow_path = flow_path
        self._bin = mitmdump_bin
        self._proc: subprocess.Popen | None = None

    def __enter__(self) -> "MitmProxyRecorder":
        self._flow_path.parent.mkdir(parents=True, exist_ok=True)
        self._proc = subprocess.Popen(
            [
                self._bin,
                "-q",
                "--listen-port",
                str(self._port),
                "--set",
                "block_global=false",
                # Apps call the emulator's host alias (10.0.2.2). mitmproxy runs
                # ON the host (or in the runner container next to the bundled
                # mock backend), where 10.0.2.2 is unroutable, so forward it to
                # loopback or every upstream connect just times out.
                "--map-remote",
                "|//10.0.2.2:|//127.0.0.1:",
                "-w",
                str(self._flow_path),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self._wait_listening()
        logger.info("mitmdump recording on :{} -> {}", self._port, self._flow_path)
        return self

    def _wait_listening(self, timeout: float = 15.0) -> None:
        """Block until mitmdump accepts connections, so the app isn't launched
        into a proxy that isn't up yet (its request would be lost)."""
        import socket
        import time

        deadline = time.time() + timeout
        while time.time() < deadline:
            if self._proc is not None and self._proc.poll() is not None:
                raise RuntimeError(f"mitmdump exited early (code {self._proc.returncode})")
            try:
                with socket.create_connection(("127.0.0.1", self._port), timeout=0.5):
                    return
            except OSError:
                time.sleep(0.2)
        logger.warning("mitmdump not accepting on :{} after {}s", self._port, timeout)

    def __exit__(self, *exc) -> None:
        if self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=10)
            except subprocess.TimeoutExpired:  # pragma: no cover - cleanup
                self._proc.kill()

    def capture(self) -> NetworkCapture:
        return NetworkCapture.from_flow_file(self._flow_path)
