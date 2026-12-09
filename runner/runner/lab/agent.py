"""MASDojo lab agent: makes the emulator a live, in-browser lab.

Runs on the host that owns the emulator (next to the grading runner), talks to
the backend only through Redis:

  * screen  - streams the device display (emulator gRPC, adb fallback) and
              injects the learner's taps / keys / text;
  * proxy   - runs the lab's intercepting proxy (mitmproxy + proxy_addon) and
              keeps the device routed through it: HTTP history, intercept,
              repeater in the browser;
  * prepare - on "Launch lab": installs the task's target app, checks
              frida-server, plants this learner's per-learner data on the device
              (files in the app sandbox, log lines, the app's traffic), launches
              the app (with the learner's launch extras) and reports progress.

    python -m runner.lab.agent          (or: make lab-host)
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import redis
import yaml
from loguru import logger

from runner.config import config
from runner.lab import keys
from runner.lab.proxy_addon import parse_raw_request
from runner.seeds import derive_seed, generate_challenge

TASK_ID_RE = re.compile(r"^[0-9a-z][0-9a-z-]{1,80}$")
DEFAULT_PACKAGE = "org.masdojo.vaultbank"
DEFAULT_PROXY_PORT = int(os.environ.get("LAB_PROXY_PORT", "8082"))
REPO_ROOT = config.tasks_root.parent
ADB = os.environ.get("ADB", "adb")


class Device:
    """adb helpers for the lab (root shell assumed: `make avd-up` roots the AVD)."""

    def __init__(self, serial: str) -> None:
        self.serial = serial

    def run(self, *args: str, timeout: int = 60, check: bool = False) -> str:
        p = subprocess.run([ADB, "-s", self.serial, *args], capture_output=True, text=True, timeout=timeout)
        if check and p.returncode != 0:
            raise RuntimeError(f"adb {' '.join(args)[:80]} failed: {(p.stderr or p.stdout).strip()[:300]}")
        return p.stdout

    def sh(self, cmd: str, timeout: int = 60, check: bool = False) -> str:
        return self.run("shell", cmd, timeout=timeout, check=check)

    def online(self) -> bool:
        try:
            return self.run("get-state", timeout=5).strip() == "device"
        except Exception:  # noqa: BLE001
            return False

    def foreground(self) -> str:
        out = self.sh("dumpsys activity activities | grep -m1 -E 'topResumedActivity|mResumedActivity'", timeout=10)
        m = re.search(r"\s([\w.]+)/", out)
        return m.group(1) if m else ""


class ProxyProcess:
    """The lab's mitmdump, bound to the host loopback (the emulator reaches it as 10.0.2.2)."""

    def __init__(self, port: int, slot: str) -> None:
        self.port = port
        self.slot = slot
        self.proc: subprocess.Popen | None = None

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def ensure(self) -> None:
        if self.alive():
            return
        # A proxy left behind by an earlier agent would hold the port and make
        # every start fail (and keep serving old code): clear it first.
        subprocess.run(["pkill", "-f", f"mitmdump.*-p {self.port} .*proxy_addon.py"], check=False)
        time.sleep(0.3)
        addon = Path(__file__).with_name("proxy_addon.py")
        mitmdump = Path(sys.executable).with_name("mitmdump")
        cmd = [
            str(mitmdump if mitmdump.exists() else "mitmdump"),
            "--listen-host", "127.0.0.1", "-p", str(self.port), "-q",
            "-s", str(addon),
            "--set", f"ignore_hosts={keys.IGNORE_HOSTS}",
            "--set", "connection_strategy=lazy",
            "--set", "block_global=false",
        ]
        env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[2]), LAB_SLOT=self.slot)
        logger.info("starting lab proxy on 127.0.0.1:{}", self.port)
        self.proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for _ in range(50):
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=0.2):
                    return
            except OSError:
                if self.proc.poll() is not None:
                    err = (self.proc.stderr.read() or b"").decode()[-400:] if self.proc.stderr else ""
                    raise RuntimeError(f"lab proxy exited: {err}")
                time.sleep(0.1)

    def stop(self) -> None:
        if self.alive():
            self.proc.terminate()


def task_meta(task_id: str) -> tuple[Path, dict]:
    if not TASK_ID_RE.match(task_id):
        raise ValueError("bad task id")
    pkg_dir = config.tasks_root / task_id
    meta_file = pkg_dir / "task.yaml"
    meta = yaml.safe_load(meta_file.read_text()) if meta_file.is_file() else {}
    return pkg_dir, meta or {}


def target_for(pkg_dir: Path, meta: dict) -> tuple[str, Path | None, str | None]:
    """(package, apk, launch activity) the lab runs for a task."""
    apk = pkg_dir / "app" / "target.apk"
    package = meta.get("app_package") or DEFAULT_PACKAGE
    if not apk.is_file() or not meta.get("app_package"):
        apk = REPO_ROOT / "apps" / "vaultbank" / "MASDojo.apk"
        package = meta.get("app_package") or DEFAULT_PACKAGE
    return package, (apk if apk.is_file() else None), meta.get("launch_activity")


def _app_subtree(path: str, package: str) -> str | None:
    """/data/data/<pkg>/files/lab/x -> /data/data/<pkg>/files (None outside the sandbox)."""
    root = f"/data/data/{package}/"
    if not path.startswith(root):
        return None
    first = path[len(root):].split("/", 1)[0]
    return root + first if first else None


def _split(raw: str) -> tuple[list[str], str]:
    raw = raw.replace("\r\n", "\n")
    head, sep, body = raw.partition("\n\n")
    return head.split("\n"), body


def _host_of(lines: list[str]) -> str:
    for line in lines[1:]:
        if line.lower().startswith("host:"):
            return line.split(":", 1)[1].strip()
    return ""


def request_key(raw: str) -> tuple[str, str, str]:
    """(METHOD, host without port, path without query) of a raw request."""
    lines, _ = _split(raw)
    parts = lines[0].split(" ")
    method, target = parts[0].upper(), parts[1] if len(parts) > 1 else "/"
    m = re.match(r"^https?://([^/]+)(/.*)?$", target)
    if m:
        authority, path = m.group(1), m.group(2) or "/"
    else:
        authority, path = _host_of(lines), target
    return method, authority.split(":")[0], path.split("?", 1)[0]


def proxy_form(raw: str, scripted: bool = False) -> str:
    """A raw request as the device sends it to an HTTP proxy.

    Authors write ordinary requests (`GET /path HTTP/1.1` + Host); a proxy
    wants the absolute URL on the request line. CONNECT lines pass through.
    """
    lines, body = _split(raw)
    parts = lines[0].split(" ")
    if len(parts) >= 2 and parts[0].upper() != "CONNECT" and parts[1].startswith("/"):
        parts[1] = f"http://{_host_of(lines)}{parts[1]}"
        lines[0] = " ".join(parts)
    lines = [ln for ln in lines if not ln.lower().startswith(("connection:", "content-length:"))]
    if parts[0].upper() != "CONNECT":
        if body:
            lines.append(f"Content-Length: {len(body.encode())}")
        lines.append("Connection: close")
    if scripted:
        lines.append("X-MASDojo-Scripted: 1")
    return "\r\n".join(lines) + "\r\n\r\n" + body


def send_raw_via_proxy(raw: str, scheme: str, host: str, port: int, port_proxy: int, source: str) -> tuple[str, int]:
    """Send an HTTP request (Burp-style raw text) through the lab proxy; return raw response + ms."""
    method, path, version, headers, body = parse_raw_request(raw)
    if not path.startswith("/"):
        path = "/" + path
    default = 443 if scheme == "https" else 80
    authority = host if port == default else f"{host}:{port}"
    lines = [f"{method} {scheme}://{authority}{path} {version}"]
    seen = set()
    for k, v in headers:
        lk = k.lower()
        if lk in ("content-length", "connection", "proxy-connection"):
            continue
        seen.add(lk)
        lines.append(f"{k}: {v}")
    if "host" not in seen:
        lines.append(f"Host: {authority}")
    if body or method in ("POST", "PUT", "PATCH"):
        lines.append(f"Content-Length: {len(body)}")
    lines.append("Connection: close")
    lines.append(f"X-MASDojo-Source: {source}")
    data = ("\r\n".join(lines) + "\r\n\r\n").encode() + body
    t0 = time.time()
    chunks = []
    with socket.create_connection(("127.0.0.1", port_proxy), timeout=20) as s:
        s.sendall(data)
        while True:
            try:
                c = s.recv(65536)
            except socket.timeout:
                break
            if not c:
                break
            chunks.append(c)
            if sum(map(len, chunks)) > 2 * 1024 * 1024:
                break
    return b"".join(chunks).decode("utf-8", "replace"), int((time.time() - t0) * 1000)


class LabDevice:
    """One emulator plus its private stream and intercepting proxy."""

    def __init__(self, serial: str) -> None:
        self.serial = serial
        self.slot = keys.slot_of(serial)
        self.dev = Device(serial)
        self.port = keys.proxy_port(self.slot)
        self.proxy = ProxyProcess(self.port, self.slot)
        self.screen = None

    def start(self, stop: threading.Event, rbin: redis.Redis) -> None:
        from runner.lab.screen import Screen

        self.screen = Screen(self.serial, config.android_sdk_root, ADB, rbin)
        threading.Thread(target=self.screen.run_frames, args=(stop,), daemon=True).start()
        threading.Thread(target=self.screen.run_input, args=(stop, rbin), daemon=True).start()
        try:
            self.proxy.ensure()
        except Exception as exc:  # noqa: BLE001
            logger.error("proxy for {} failed to start: {}", self.serial, exc)

    def stop(self) -> None:
        self.proxy.stop()

    def info(self) -> dict:
        mode = self.screen.mode if self.screen else None
        return {
            "serial": self.serial, "port": self.port, "slot": self.slot, "screen": mode,
            "width": self.screen.width if self.screen else 0,
            "height": self.screen.height if self.screen else 0,
            "proxy_alive": self.proxy.alive(), "device_online": self.dev.online(),
        }


class LabAgent:
    def __init__(self) -> None:
        self.r = redis.Redis.from_url(config.redis_url, decode_responses=True)
        self.rb = redis.Redis.from_url(config.redis_url, decode_responses=False)
        # One agent per host, one LabDevice per emulator found on it. Sessions
        # are pinned to a device by the backend; the two never drift (a session
        # falling back to another phone would show the wrong screen).
        serials = config.emulator_serials or [config.emulator_serial]
        self.devices: dict[str, LabDevice] = {s: LabDevice(s) for s in serials if s}
        self.serial = next(iter(self.devices), config.emulator_serial)
        self.stop = threading.Event()
        self.pool = ThreadPoolExecutor(max_workers=8)
        self.dev_locks: dict[str, threading.Lock] = {s: threading.Lock() for s in self.devices}

    def device_for(self, serial: str | None) -> LabDevice:
        return self.devices.get(serial or "") or self.devices[self.serial]

    def _session_serials(self) -> set[str]:
        try:
            return set(self.r.hvals(keys.SESSION_DEV))
        except Exception:  # noqa: BLE001
            return set()

    # ── lifecycle ──────────────────────────────────────────────────────────
    def run(self) -> None:
        signal.signal(signal.SIGTERM, lambda *_: self.stop.set())
        logger.info("lab agent: devices {} (repo {})", ", ".join(self.devices), REPO_ROOT)
        for d in self.devices.values():
            d.start(self.stop, self.rb)
            logger.info("{}: screen via {} ({}x{})", d.serial, d.screen.mode, d.screen.width, d.screen.height)
        threads = [
            threading.Thread(target=self._heartbeat, daemon=True),
            threading.Thread(target=self._keeper, daemon=True),
            threading.Thread(target=self._reaper, daemon=True),
        ]
        for t in threads:
            t.start()
        try:
            while not self.stop.is_set():
                item = self.r.blpop([keys.CMD_Q], timeout=1)
                if item:
                    self.pool.submit(self._dispatch, item[1])
        except KeyboardInterrupt:
            pass
        finally:
            self.stop.set()
            for d in self.devices.values():
                d.stop()

    def _reaper(self) -> None:
        """Clear proxy routing on phones no session is pinned to any more."""
        while not self.stop.is_set():
            self.stop.wait(6)
            pinned = self._session_serials()
            for d in self.devices.values():
                if d.serial in pinned or self.r.exists(keys.DEVICE_BUSY):
                    continue
                try:
                    if d.dev.online() and d.dev.sh("settings get global http_proxy", timeout=10).strip() != ":0":
                        d.dev.sh("settings put global http_proxy :0", timeout=10)
                except Exception:  # noqa: BLE001
                    pass

    def _heartbeat(self) -> None:
        while not self.stop.is_set():
            devices = [d.info() for d in self.devices.values()]
            first = devices[0] if devices else {}
            hb = {
                "ts": time.time(),
                # Kept for older backends: the first device, flat.
                "serial": first.get("serial"),
                "device_online": first.get("device_online"),
                "screen": first.get("screen"),
                "width": first.get("width"),
                "height": first.get("height"),
                "proxy_port": first.get("port"),
                "proxy_alive": first.get("proxy_alive"),
                "devices": devices,
            }
            self.r.set(keys.AGENT, json.dumps(hb), ex=15)
            self.stop.wait(4)

    def _keeper(self) -> None:
        """While a lab session is active, keep the proxy up and the device routed through it."""
        while not self.stop.is_set():
            self.stop.wait(3)
            try:
                if not self._session_serials() or self.r.exists(keys.DEVICE_BUSY):
                    continue
                for d in self.devices.values():
                    want = f"10.0.2.2:{d.port}"
                    d.proxy.ensure()
                    cur = d.dev.sh("settings get global http_proxy", timeout=10).strip()
                    if cur != want:
                        d.dev.sh(f"settings put global http_proxy {want}", timeout=10)
            except Exception as exc:  # noqa: BLE001
                logger.debug("keeper: {}", exc)

    # ── RPC ────────────────────────────────────────────────────────────────
    def _dispatch(self, raw: str) -> None:
        try:
            req = json.loads(raw)
        except ValueError:
            return
        rid, op = req.get("id"), req.get("op")
        try:
            fn = getattr(self, f"op_{op}", None)
            if fn is None:
                raise ValueError(f"unknown op {op!r}")
            result = {"ok": True, "result": fn(**(req.get("args") or {}))}
        except Exception as exc:  # noqa: BLE001
            logger.warning("lab op {} failed: {}", op, exc)
            result = {"ok": False, "error": str(exc)[:500]}
        if rid:
            key = keys.REPLY.format(id=rid)
            self.r.rpush(key, json.dumps(result))
            self.r.expire(key, 60)

    # prepare / relaunch / reset ------------------------------------------------
    def _progress(self, session: int, stages: list[dict], state: str, error: str | None = None) -> None:
        doc = {"state": state, "stages": stages, "error": error, "ts": time.time()}
        self.r.set(keys.PREP.format(session=session), json.dumps(doc), ex=6 * 3600)

    def op_prepare(self, session_id: int, user_id: int, task_id: str, serial: str | None = None) -> dict:
        d = self.device_for(serial)
        with self.dev_locks[d.serial]:
            try:
                return self._prepare(int(session_id), int(user_id), task_id, d)
            finally:
                self.r.hset(keys.SESSION_DEV, str(session_id), d.serial)

    def _prepare(self, session_id: int, user_id: int, task_id: str, d: LabDevice) -> dict:
        dev = d.dev
        pkg_dir, meta = task_meta(task_id)
        package, apk, activity = target_for(pkg_dir, meta)
        spec = generate_challenge(pkg_dir, derive_seed(user_id, task_id)) or {}
        device = spec.get("device") or {}
        labels = [
            ("device", f"Attach to {d.serial}"),
            ("app", f"Install {package}"),
            ("frida", "frida-server on the device"),
            ("proxy", f"Route the device through the lab proxy (10.0.2.2:{d.port})"),
            ("data", "Plant your per-learner data on the device"),
            ("launch", f"Launch {package}"),
        ]
        stages = [{"key": k, "label": lbl, "state": "todo", "detail": ""} for k, lbl in labels]

        def step(key: str, state: str, detail: str = "") -> None:
            for s in stages:
                if s["key"] == key:
                    s["state"], s["detail"] = state, detail
            self._progress(session_id, stages, "running")

        active = {
            "session_id": session_id, "user_id": user_id, "task_id": task_id,
            "serial": d.serial, "slot": d.slot, "proxy_port": d.port,
            "package": package, "activity": activity, "extras": spec.get("launch_extras") or {},
        }
        self.r.set(keys.ACTIVE, json.dumps(active))
        self.r.delete(keys.SINK)
        current = "device"
        try:
            step("device", "running")
            if not dev.online():
                raise RuntimeError(f"{d.serial} is offline. Start it with `make avd-up`.")
            boot = dev.sh("getprop sys.boot_completed", timeout=10).strip()
            if boot != "1":
                raise RuntimeError("the emulator is still booting, try again in a moment")
            rel = dev.sh("getprop ro.build.version.release", timeout=10).strip()
            step("device", "done", f"Android {rel}, root shell")

            current = "app"
            step("app", "running")
            step("app", "done", self._ensure_installed(package, apk, dev))

            current = "frida"
            step("frida", "running")
            step("frida", "done", self._ensure_frida(dev))

            current = "proxy"
            step("proxy", "running")
            d.proxy.ensure()
            dev.sh(f"settings put global http_proxy 10.0.2.2:{d.port}", timeout=10)
            step("proxy", "done", f"HTTP and the scenario's HTTPS via the lab proxy; {self._ensure_ca(dev)}")

            current = "data"
            step("data", "running")
            step("data", "done", self._plant(package, device, dev) or "nothing to plant for this task")

            current = "launch"
            step("launch", "running")
            self._launch(active, d)
            step("launch", "done", f"{package} is in the foreground")
            self._progress(session_id, stages, "ready")
            self._emit_traffic(device, d, delay=2.0)
            return {"state": "ready"}
        except Exception as exc:  # noqa: BLE001
            step(current, "error", str(exc)[:300])
            self._progress(session_id, stages, "error", str(exc)[:300])
            raise

    def _ensure_installed(self, package: str, apk: Path | None, dev: Device) -> str:
        installed = bool(dev.sh(f"pm path {shlex.quote(package)}", timeout=20).strip())
        if apk is None:
            if installed:
                return "already installed"
            raise RuntimeError(f"{package} is not installed and no APK is built (run `make apps`)")
        digest = hashlib.sha256(apk.read_bytes()).hexdigest()
        marker = f"masdojo:lab:installed:{self.serial}:{package}"
        if installed and self.r.get(marker) == digest:
            return "already installed (up to date)"
        out = dev.run("install", "-r", "-g", str(apk), timeout=180)
        if "Success" not in out:
            dev.run("uninstall", package, timeout=60)
            out = dev.run("install", "-r", "-g", str(apk), timeout=180)
            if "Success" not in out:
                raise RuntimeError(f"install failed: {out.strip()[-300:]}")
        self.r.set(marker, digest)
        return f"installed {apk.name}"

    def _ensure_ca(self, dev: Device) -> str:
        """Trust the lab proxy's CA on the device (user store, like installing
        Burp's certificate), so HTTPS to the scenario's hosts can be decrypted.
        Apps that only trust system CAs, or pin, still refuse it."""
        pem = Path("~/.mitmproxy/mitmproxy-ca-cert.pem").expanduser()
        for _ in range(30):  # mitmdump writes it on first start
            if pem.is_file():
                break
            time.sleep(0.2)
        if not pem.is_file():
            return "no proxy CA yet, HTTPS stays opaque"
        try:
            h = subprocess.run(
                ["openssl", "x509", "-inform", "PEM", "-subject_hash_old", "-noout", "-in", str(pem)],
                capture_output=True, text=True, timeout=10, check=True,
            ).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return "openssl not found, HTTPS stays opaque"
        dest = f"/data/misc/user/0/cacerts-added/{h}.0"
        local_sha = hashlib.sha256(pem.read_bytes()).hexdigest()
        if local_sha in dev.sh(f"sha256sum {dest} 2>/dev/null", timeout=10):
            return "lab CA trusted"
        dev.run("push", str(pem), "/data/local/tmp/.masdojo_ca.pem", timeout=30, check=True)
        dev.sh(
            "mkdir -p /data/misc/user/0/cacerts-added && "
            f"mv /data/local/tmp/.masdojo_ca.pem {dest} && chmod 644 {dest} && "
            f"chown system:system {dest} 2>/dev/null; restorecon {dest} 2>/dev/null; true",
            timeout=15,
        )
        return "lab CA installed"

    def _ensure_frida(self, dev: Device) -> str:
        if dev.sh("pidof frida-server", timeout=10).strip():
            return "running"
        if not dev.sh("ls /data/local/tmp/frida-server 2>/dev/null", timeout=10).strip():
            return "not installed (run `make avd-up`), frida tasks won't work"
        dev.sh("nohup /data/local/tmp/frida-server >/dev/null 2>&1 &", timeout=10)
        time.sleep(1.0)
        return "started" if dev.sh("pidof frida-server", timeout=10).strip() else "failed to start"

    def _plant(self, package: str, device: dict, dev: Device) -> str:
        done = []
        files = device.get("files") or []
        if files:
            uid = dev.sh(f"stat -c %u /data/data/{package}", timeout=10).strip()
            for f in files:
                path = str(f["path"]).replace("{pkg}", package)
                with tempfile.NamedTemporaryFile("wb", delete=False) as tmp:
                    data = f["content"]
                    tmp.write(data.encode() if isinstance(data, str) else data)
                tmp_dev = f"/data/local/tmp/.masdojo_{hashlib.sha1(path.encode()).hexdigest()[:10]}"
                dev.run("push", tmp.name, tmp_dev, timeout=60, check=True)
                os.unlink(tmp.name)
                parent = shlex.quote(path.rsplit("/", 1)[0])
                q = shlex.quote(path)
                cmds = [f"mkdir -p {parent}", f"mv {tmp_dev} {q}", f"chmod {f.get('mode', '660')} {q}"]
                if f.get("owner", "app") == "app" and uid.isdigit():
                    # mkdir -p ran as root: hand the whole new subtree (e.g.
                    # files/lab/) back to the app, not just the leaf.
                    top = _app_subtree(path, package)
                    cmds += [f"chown -R {uid}:{uid} {shlex.quote(top) if top else parent}"]
                cmds += [f"restorecon -R {parent} 2>/dev/null"]
                dev.sh(" && ".join(cmds[:3]) + "; " + "; ".join(cmds[3:]), timeout=20)
            done.append(f"{len(files)} file(s)")
        logs = device.get("logcat") or []
        if logs:
            script = "\n".join(
                f"log -p {shlex.quote(str(x.get('prio', 'I'))[:1].lower())} -t {shlex.quote(str(x['tag']))} {shlex.quote(str(x['msg']))}"
                for x in logs
            )
            self._run_script(script, dev)
            done.append(f"{len(logs)} log line(s)")
        if device.get("traffic"):
            done.append(f"{len(device['traffic'])} request(s) the app sends on launch")
        return ", ".join(done)

    def _run_script(self, script: str, dev: Device | None = None) -> None:
        with tempfile.NamedTemporaryFile("w", delete=False, suffix=".sh") as tmp:
            tmp.write(script + "\n")
        dev.run("push", tmp.name, "/data/local/tmp/.masdojo_run.sh", timeout=60, check=True)
        os.unlink(tmp.name)
        dev.sh("sh /data/local/tmp/.masdojo_run.sh; rm -f /data/local/tmp/.masdojo_run.sh", timeout=120)

    def _launch(self, active: dict, d: LabDevice) -> None:
        """Start the target and make sure it is on screen. Right after a grading
        run or a reinstall the first start can be swallowed (screen asleep,
        another app finishing), so wait for it, and start it once more if needed."""
        package = active["package"]
        d.dev.sh("input keyevent KEYCODE_WAKEUP; wm dismiss-keyguard", timeout=10)
        d.dev.sh(f"am force-stop {shlex.quote(package)}", timeout=15)
        fg = ""
        # A cold start on a busy emulator can exceed `am start -W`'s own wait, so
        # give the launch room and poll for the foreground rather than assume it.
        for _attempt in range(2):
            self._start(active, d.dev)
            for _ in range(60):
                fg = d.dev.foreground()
                if fg == package:
                    return
                time.sleep(0.5)
        raise RuntimeError(f"{package} did not come to the foreground (on screen: {fg or 'nothing'})")

    def _start(self, active: dict, dev: Device) -> None:
        package, activity, extras = active["package"], active.get("activity"), active.get("extras") or {}
        if activity:
            args = "".join(f" --es {shlex.quote(str(k))} {shlex.quote(str(v))}" for k, v in extras.items())
            dev.sh(f"am start -W -n {shlex.quote(package + '/' + activity)}{args}", timeout=60)
        else:
            # `monkey` silently injects nothing on some images; resolve the
            # launcher activity and start it explicitly instead.
            out = dev.sh(
                f"cmd package resolve-activity --brief -c android.intent.category.LAUNCHER {shlex.quote(package)}",
                timeout=30,
            )
            comp = out.strip().splitlines()[-1].strip() if out.strip() else ""
            if "/" not in comp:
                raise RuntimeError(f"{package} has no launcher activity")
            dev.sh(f"am start -W -n {shlex.quote(comp)}", timeout=60)

    def _register_sinks(self, device: dict) -> None:
        """Responses for the scenario's stand-in hosts (*.example, ...)."""
        self.r.delete(keys.SINK)
        for t in device.get("traffic") or []:
            if isinstance(t, dict) and t.get("response"):
                method, host, path = request_key(t["raw"])
                if host:
                    self.r.hset(keys.SINK, f"{method} {host}{path}", json.dumps(t["response"]))

    def _emit_traffic(self, device: dict, d: LabDevice, delay: float = 0.0) -> None:
        """Send the app's scripted traffic FROM the device, through the lab proxy."""
        reqs = device.get("traffic") or []
        if not reqs:
            return
        self._register_sinks(device)

        dev = d.dev

        def go() -> None:
            time.sleep(delay)
            lines = []
            for i, t in enumerate(reqs):
                raw = proxy_form(t["raw"] if isinstance(t, dict) else str(t), scripted=True)
                with tempfile.NamedTemporaryFile("w", delete=False, newline="") as tmp:
                    tmp.write(raw)
                dev.run("push", tmp.name, f"/data/local/tmp/.masdojo_req{i}", timeout=30)
                os.unlink(tmp.name)
                # Keep stdin open: toybox nc half-closes on EOF and the proxy
                # drops a request whose client went away before the response.
                req = f"/data/local/tmp/.masdojo_req{i}"
                lines.append(f"((cat {req}; sleep 3) | nc -w 3 10.0.2.2 {d.port} >/dev/null 2>&1; rm -f {req}) &")
                lines.append("sleep 0.4")
            lines.append("wait")
            try:
                self._run_script("\n".join(lines), dev)
            except Exception as exc:  # noqa: BLE001
                logger.warning("traffic emission failed: {}", exc)

        threading.Thread(target=go, daemon=True).start()

    def _active(self) -> dict:
        raw = self.r.get(keys.ACTIVE)
        if not raw:
            raise RuntimeError("no lab session is active")
        return json.loads(raw)

    def _spec_device(self, active: dict) -> dict:
        pkg_dir, _ = task_meta(active["task_id"])
        spec = generate_challenge(pkg_dir, derive_seed(int(active["user_id"]), active["task_id"])) or {}
        return spec.get("device") or {}

    def _dev_for_active(self) -> LabDevice:
        return self.device_for(self._active().get("serial"))

    def op_relaunch(self) -> dict:
        active = self._active()
        d = self._dev_for_active()
        self._launch(active, d)
        self._emit_traffic(self._spec_device(active), d, delay=2.0)
        return {"package": active["package"]}

    def op_reset(self) -> dict:
        """Wipe the app's data, re-plant this learner's data, relaunch."""
        active = self._active()
        device = self._spec_device(active)
        d = self._dev_for_active()
        d.dev.sh(f"pm clear {shlex.quote(active['package'])}", timeout=30)
        self._plant(active["package"], device, d.dev)
        self._launch(active, d)
        self._emit_traffic(device, d, delay=2.0)
        return {"package": active["package"]}

    def op_release(self) -> dict:
        try:
            self.r.hdel(keys.SESSION_DEV, str(self._active().get("session_id")))
        except Exception:  # noqa: BLE001 - session already gone
            pass
        self.r.delete(keys.ACTIVE)
        if not self.r.exists(keys.DEVICE_BUSY):
            self.devices[self.serial].dev.sh("settings put global http_proxy :0", timeout=10)
        return {}

    def op_probe(self, serial: str | None = None) -> dict:
        dev = self.device_for(serial).dev
        return {
            "foreground": dev.foreground(),
            "frida": bool(dev.sh("pidof frida-server", timeout=10).strip()),
            "proxy": dev.sh("settings get global http_proxy", timeout=10).strip(),
        }

    def op_repeat(self, raw: str, scheme: str, host: str, port: int, proxy_port: int | None = None) -> dict:
        if scheme not in ("http", "https"):
            raise ValueError("scheme must be http or https")
        if scheme == "https":
            raise ValueError("the lab proxy does not decrypt TLS; repeat over http")
        if not re.match(r"^[A-Za-z0-9.-]{1,253}$", host):
            raise ValueError("bad host")
        resp, ms = send_raw_via_proxy(raw, scheme, host, int(port), int(proxy_port or self.devices[self.serial].port), "repeater")
        return {"response": resp, "ms": ms}


def main() -> None:
    logger.remove()
    logger.add(sys.stderr, level=os.environ.get("LOG_LEVEL", "INFO"))
    LabAgent().run()


if __name__ == "__main__":
    main()
