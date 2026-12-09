"""Live device screen + input for the browser.

Frames go out as JPEG on a Redis pubsub channel (the backend relays them to the
browser over a WebSocket); input events come back on a Redis list. Frames are
only produced while somebody is watching that device (the backend keeps
it in the WATCHED set).
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shlex
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

import redis
from loguru import logger

from runner.lab import keys

# Browser key name -> (emulator gRPC W3C key, adb keyevent)
KEYMAP = {
    "back": ("GoBack", "4"),
    "home": ("GoHome", "3"),
    "recents": ("AppSwitch", "187"),
    "enter": ("Enter", "66"),
    "backspace": ("Backspace", "67"),
    "tab": ("Tab", "61"),
    "up": ("ArrowUp", "19"),
    "down": ("ArrowDown", "20"),
    "left": ("ArrowLeft", "21"),
    "right": ("ArrowRight", "22"),
    "escape": ("Escape", "111"),
}


def _jpeg(img: Any, quality: int = 92) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, subsampling=0, optimize=True)
    return buf.getvalue()


class Screen:
    """Picks the best transport (emulator gRPC, else adb) and runs the loops."""

    def __init__(self, serial: str, sdk_root: Path, adb_bin: str, rbin: redis.Redis) -> None:
        self.serial = serial
        self.slot = keys.slot_of(serial)
        self.adb_bin = adb_bin
        self.r = rbin
        self.grpc = None
        self.width = self.height = 0
        self.mode = "adb"
        # The tiny workshop AVD reports a 320x640 physical display to gRPC even
        # after Android applies a higher wm-size override. Prefer adb screencap on
        # that AVD so the browser receives the real 720x1440 framebuffer instead
        # of enlarging a low-resolution stream.
        prefer_adb = os.environ.get("MASDOJO_SCREEN_TRANSPORT") == "adb"
        try:
            if prefer_adb:
                raise RuntimeError("adb screen transport requested")
            from runner.lab.emulator_grpc import EmulatorGrpc

            self.grpc = EmulatorGrpc(serial, sdk_root)
            self.width, self.height = self.grpc.width, self.grpc.height
            if self.width < 600:
                raise RuntimeError(f"gRPC framebuffer is only {self.width}x{self.height}")
            self.mode = "grpc"
        except Exception as exc:  # noqa: BLE001 - any failure means "use adb"
            self.grpc = None
            logger.info("emulator gRPC unavailable ({}); using adb screencap", exc)
            self._probe_adb_size()
        self._busy_lock = threading.Lock()

    # ── helpers ────────────────────────────────────────────────────────────
    def _adb(self, *args: str, timeout: int = 10) -> subprocess.CompletedProcess:
        return subprocess.run([self.adb_bin, "-s", self.serial, *args], capture_output=True, timeout=timeout)

    def _probe_adb_size(self) -> None:
        try:
            out = self._adb("shell", "wm", "size").stdout.decode()
            w, h = out.strip().rsplit(" ", 1)[-1].split("x")
            self.width, self.height = int(w), int(h)
        except Exception:  # noqa: BLE001
            self.width, self.height = 1080, 2400

    def _watching(self) -> bool:
        # Watched per device, so three learners on three phones cost three
        # streams and an unwatched phone costs none.
        return bool(self.r.sismember(keys.AGGREGATE, self.slot))

    def _publish(self, jpg: bytes) -> None:
        self.r.set(keys.screen_last(self.slot), jpg, ex=60)
        self.r.publish(keys.screen_ch(self.slot), jpg)

    # ── frames ─────────────────────────────────────────────────────────────
    def run_frames(self, stop: threading.Event) -> None:
        from PIL import Image

        while not stop.is_set():
            if not self._watching():
                time.sleep(0.4)
                continue
            if self.grpc is not None:
                try:
                    self._grpc_frames(stop, Image)
                except Exception as exc:  # noqa: BLE001 - stream ended / emulator gone
                    if not stop.is_set():
                        logger.debug("screen stream ended: {}", exc)
                        time.sleep(0.5)
            else:
                self._adb_frame(Image)
                time.sleep(0.25)

    def _grpc_frames(self, stop: threading.Event, Image: Any) -> None:
        # streamScreenshot only pushes on change; stop it once nobody watches.
        def watchdog() -> None:
            while not stop.is_set() and self._watching():
                time.sleep(1.0)
            self.grpc.stop_frames()

        threading.Thread(target=watchdog, daemon=True).start()
        for raw, w, h in self.grpc.frames():
            self.width, self.height = w, h
            self._publish(_jpeg(Image.frombytes("RGB", (w, h), raw)))
            if stop.is_set():
                break

    def _adb_frame(self, Image: Any) -> None:
        try:
            png = self._adb("exec-out", "screencap", "-p").stdout
            if not png:
                return
            h = hashlib.sha1(png).digest()
            if h == getattr(self, "_last_hash", None) and self.r.exists(keys.screen_last(self.slot)):
                return
            self._last_hash = h
            img = Image.open(io.BytesIO(png)).convert("RGB")
            self.width, self.height = img.size
            self._publish(_jpeg(img))
        except Exception as exc:  # noqa: BLE001
            logger.debug("screencap failed: {}", exc)

    # ── input ──────────────────────────────────────────────────────────────
    def run_input(self, stop: threading.Event, rtext: redis.Redis) -> None:
        down_at: tuple[int, int, float] | None = None
        while not stop.is_set():
            item = rtext.blpop([keys.input_q(self.slot)], timeout=1)
            if not item:
                continue
            try:
                ev = json.loads(item[1])
                down_at = self._handle(ev, down_at)
            except Exception as exc:  # noqa: BLE001 - never let one bad event kill input
                logger.debug("input event failed: {} ({})", exc, item[1][:200])

    def _xy(self, ev: dict) -> tuple[int, int]:
        x = min(max(float(ev.get("x", 0)), 0.0), 1.0)
        y = min(max(float(ev.get("y", 0)), 0.0), 1.0)
        return int(x * (self.width - 1)), int(y * (self.height - 1))

    def _handle(self, ev: dict, down_at: tuple[int, int, float] | None):
        t = ev.get("t")
        if t in ("down", "move", "up"):
            x, y = self._xy(ev)
            if self.grpc is not None:
                self.grpc.mouse(x, y, down=t != "up")
                return None
            # adb: synthesize tap / swipe from down..up
            if t == "down":
                return (x, y, time.time())
            if t == "up" and down_at:
                x0, y0, t0 = down_at
                ms = max(int((time.time() - t0) * 1000), 60)
                if abs(x - x0) < 8 and abs(y - y0) < 8 and ms < 450:
                    self._adb("shell", "input", "tap", str(x), str(y))
                else:
                    self._adb("shell", "input", "swipe", str(x0), str(y0), str(x), str(y), str(ms))
                return None
            return down_at
        if t == "key":
            name = str(ev.get("key", "")).lower()
            if name not in KEYMAP:
                return down_at
            # Keys and text always go through `input`: the emulator's gRPC
            # keyboard is ignored by headless AVDs without a hardware keyboard.
            self._adb("shell", "input", "keyevent", KEYMAP[name][1])
        elif t == "text":
            text = str(ev.get("text", ""))[:500]
            if not text:
                return down_at
            # `input text` runs in the device shell: quote it; spaces are %s.
            self._adb("shell", "input text " + shlex.quote(text.replace(" ", "%s")))
        return down_at
