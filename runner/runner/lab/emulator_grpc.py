"""The Android emulator's own gRPC control channel: screen frames + input.

Every modern emulator serves `EmulatorController` over gRPC (port 8554 for
emulator-5554) and advertises the port and a bearer token in its discovery file.
`streamScreenshot` pushes a frame whenever the display changes, which is far
smoother than polling `adb screencap`. Stubs are generated at startup from the
.proto that ships with the SDK, so there is nothing to vendor.

If gRPC is unavailable (old emulator, missing grpcio), the agent falls back to
adb (`screencap` + `input`), see `screen.AdbScreen`.
"""

from __future__ import annotations

import glob
import importlib
import os
import sys
from pathlib import Path
from typing import Any, Iterator

from loguru import logger

_DISCOVERY_DIRS = [
    "~/Library/Caches/TemporaryItems/avd/running",  # macOS
    "$XDG_RUNTIME_DIR/avd/running",  # Linux
    "/tmp/android-$USER/avd/running",
    "~/.android/avd/running",
]


def discover(console_port: int) -> dict[str, str] | None:
    """The emulator's discovery ini for a console port (5554 -> emulator-5554)."""
    for d in _DISCOVERY_DIRS:
        for ini in glob.glob(os.path.join(os.path.expandvars(os.path.expanduser(d)), "pid_*.ini")):
            try:
                kv = dict(
                    line.split("=", 1) for line in Path(ini).read_text().splitlines() if "=" in line
                )
            except OSError:
                continue
            if kv.get("port.serial") == str(console_port) and kv.get("grpc.port"):
                return kv
    return None


def _load_stubs(sdk_root: Path) -> tuple[Any, Any] | None:
    proto = sdk_root / "emulator" / "lib" / "emulator_controller.proto"
    if not proto.is_file():
        logger.info("emulator proto not found at {}", proto)
        return None
    out = Path(os.environ.get("MASDOJO_CACHE", "~/.cache/masdojo")).expanduser() / "emu_pb"
    out.mkdir(parents=True, exist_ok=True)
    if not (out / "emulator_controller_pb2_grpc.py").is_file():
        try:
            from grpc_tools import protoc
        except ImportError:
            logger.info("grpcio-tools not installed; screen falls back to adb")
            return None
        wkt = Path(protoc.__file__).parent / "_proto"  # google/protobuf/*.proto
        rc = protoc.main(
            ["protoc", f"-I{proto.parent}", f"-I{wkt}", f"--python_out={out}", f"--grpc_python_out={out}", str(proto)]
        )
        if rc != 0:
            logger.warning("protoc failed ({}) for {}", rc, proto)
            return None
    if str(out) not in sys.path:
        sys.path.insert(0, str(out))
    return importlib.import_module("emulator_controller_pb2"), importlib.import_module(
        "emulator_controller_pb2_grpc"
    )


class EmulatorGrpc:
    """Screen + input for one emulator over its gRPC controller."""

    def __init__(self, serial: str, sdk_root: Path) -> None:
        import grpc

        port = int(serial.rsplit("-", 1)[-1])
        info = discover(port)
        if info is None:
            raise RuntimeError(f"no emulator discovery file for {serial}")
        stubs = _load_stubs(sdk_root)
        if stubs is None:
            raise RuntimeError("emulator gRPC stubs unavailable")
        self.pb, pb_grpc = stubs
        self._channel = grpc.insecure_channel(f"127.0.0.1:{info['grpc.port']}")
        self.stub = pb_grpc.EmulatorControllerStub(self._channel)
        token = info.get("grpc.token")
        self._md = [("authorization", f"Bearer {token}")] if token else []
        shot = self.stub.getScreenshot(
            self.pb.ImageFormat(format=self.pb.ImageFormat.PNG, width=720, height=1440),
            metadata=self._md,
            timeout=5,
        )
        self.width, self.height = shot.format.width, shot.format.height
        self._stream = None

    def frames(self) -> Iterator[tuple[bytes, int, int]]:
        """Raw RGB888 frames, pushed by the emulator whenever the screen changes."""
        fmt = self.pb.ImageFormat(format=self.pb.ImageFormat.RGB888, width=720, height=1440)
        self._stream = self.stub.streamScreenshot(fmt, metadata=self._md)
        for img in self._stream:
            w, h = img.format.width, img.format.height
            if w and h:
                self.width, self.height = w, h
                yield img.image, w, h

    def stop_frames(self) -> None:
        if self._stream is not None:
            self._stream.cancel()
            self._stream = None

    def mouse(self, x: int, y: int, down: bool) -> None:
        self.stub.sendMouse(self.pb.MouseEvent(x=x, y=y, buttons=1 if down else 0), metadata=self._md, timeout=3)
