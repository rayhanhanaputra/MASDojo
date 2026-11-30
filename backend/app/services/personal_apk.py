"""Per-learner copies of the target APK for seeded reverse-engineering tasks.

A seeded task (e.g. 001) can declare `apk: {"replace": {old: new}}` in its
generator. We rewrite each matching string inside the APK's dex files with the
learner's own value (same length, so the dex string table and offsets stay
intact), then fix the dex header's SHA-1 signature and Adler-32 checksum, so
jadx/apktool open it exactly like the original. The result is a *decompile-only*
copy: the APK signature no longer matches, which is fine for static analysis
(install the regular MASDojo.apk on the emulator).
"""

from __future__ import annotations

import hashlib
import io
import zipfile
import zlib
from pathlib import Path

PERSONAL_APK_NAME = "MASDojo-yours.apk"


def _fix_dex_header(dex: bytearray) -> None:
    # Header layout: magic[8] checksum[4] signature[20] ... ; the signature is
    # SHA-1 over everything after it, the checksum Adler-32 over everything
    # after itself (so compute the signature first).
    dex[12:32] = hashlib.sha1(bytes(dex[32:])).digest()
    dex[8:12] = (zlib.adler32(bytes(dex[12:])) & 0xFFFFFFFF).to_bytes(4, "little")


def personalize(base_apk: Path, replace: dict[str, str]) -> bytes:
    """Return a copy of `base_apk` with each `old` dex string replaced by `new`.

    Raises ValueError if a replacement changes length or the string is absent
    (the task would otherwise silently serve the shared, un-seeded answer)."""
    pairs = []
    for old, new in replace.items():
        if len(old.encode()) != len(new.encode()):
            raise ValueError("personalized strings must keep their length")
        pairs.append((old.encode(), new.encode()))

    found = {old: 0 for old, _ in pairs}
    out = io.BytesIO()
    with zipfile.ZipFile(base_apk) as src, zipfile.ZipFile(out, "w") as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename.endswith(".dex"):
                patched = bytearray(data)
                touched = False
                for old, new in pairs:
                    n = patched.count(old)
                    if n:
                        found[old] += n
                        patched = bytearray(bytes(patched).replace(old, new))
                        touched = True
                if touched:
                    _fix_dex_header(patched)
                    data = bytes(patched)
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            dst.writestr(zi, data)
    missing = [o.decode() for o, n in found.items() if n == 0]
    if missing:
        raise ValueError(f"string(s) not found in the target APK: {missing}")
    return out.getvalue()
