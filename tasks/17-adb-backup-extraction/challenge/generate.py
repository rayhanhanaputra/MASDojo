"""Seeded challenge generator for 023 — adb backup extraction.

A real Android backup file (`adb backup` format: a 24-byte "ANDROID BACKUP"
header, then a zlib-deflated tar) is planted on the lab device at
/sdcard/Download/vaultbank.ab (`device.files`). The learner pulls it with adb and
unpacks it themselves — strip the header, inflate, untar — which is the whole
point of the task. The recovery key is inside the app's private `notes.txt`.
Seeded per learner; the archive is deterministic for a given seed.
"""

from __future__ import annotations

import io
import random
import tarfile
import zlib
from typing import Any

_PKG = "org.masdojo.vaultbank"
_DEVICE_PATH = "/sdcard/Download/vaultbank.ab"
# Unencrypted, compressed backup, format version 5 (Android 7+). 24 bytes.
_AB_HEADER = b"ANDROID BACKUP\n5\n1\nnone\n"


def _add(tar: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name=name)
    info.size = len(data)
    info.mtime = 0
    tar.addfile(info, io.BytesIO(data))


def generate(seed: str) -> dict[str, Any]:
    rng = random.Random(seed)
    key = "rec_" + "".join(rng.choice("0123456789abcdef") for _ in range(24))
    chore = rng.choice(["buy milk", "call the bank", "renew passport", "water plants"])
    notes = f"note#1: {chore}\nnote#2: recovery phrase -> {key}\n".encode()

    # Deterministic tar (mtime fixed), laid out like a real adb backup.
    tar_buf = io.BytesIO()
    with tarfile.open(fileobj=tar_buf, mode="w") as tar:
        _add(tar, f"apps/{_PKG}/_manifest", f"1\n{_PKG}\n1\n34\n".encode())
        _add(tar, f"apps/{_PKG}/sp/prefs.xml",
             b"<?xml version='1.0' encoding='utf-8' standalone='yes' ?>\n"
             b'<map>\n    <boolean name="onboarded" value="true" />\n</map>\n')
        _add(tar, f"apps/{_PKG}/f/notes.txt", notes)
    backup = _AB_HEADER + zlib.compress(tar_buf.getvalue(), 9)

    return {
        "answer": key,
        "files": {},
        "device": {
            "files": [{"path": _DEVICE_PATH, "content": backup, "owner": "shell", "mode": "664"}],
        },
    }
