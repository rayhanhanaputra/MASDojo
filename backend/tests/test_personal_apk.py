"""Per-learner APK copies for seeded RE tasks (001)."""

from __future__ import annotations

import hashlib
import io
import zipfile
import zlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.services.personal_apk import PERSONAL_APK_NAME, personalize
from tests.test_api import _seed_task

SHIPPED = "msd_live_sk_8f3c1d77a94b42e0b6c5e9f0a1d2c3b4"


def _fake_dex(payload: bytes) -> bytes:
    body = bytearray(b"dex\n035\x00" + b"\x00" * 24 + payload)
    body[12:32] = hashlib.sha1(bytes(body[32:])).digest()
    body[8:12] = (zlib.adler32(bytes(body[12:])) & 0xFFFFFFFF).to_bytes(4, "little")
    return bytes(body)


def _apk(tmp_path, payload=b"\x2b" + SHIPPED.encode() + b"\x00tail"):
    p = tmp_path / "MASDojo.apk"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("classes.dex", _fake_dex(payload))
        z.writestr("AndroidManifest.xml", b"manifest")
    return p


def _dex_ok(dex: bytes) -> bool:
    return (
        dex[12:32] == hashlib.sha1(dex[32:]).digest()
        and int.from_bytes(dex[8:12], "little") == zlib.adler32(dex[12:]) & 0xFFFFFFFF
    )


def test_personalize_rewrites_string_and_fixes_dex_header(tmp_path):
    mine = "msd_live_sk_" + "a" * 32
    out = personalize(_apk(tmp_path), {SHIPPED: mine})
    with zipfile.ZipFile(io.BytesIO(out)) as z:
        dex = z.read("classes.dex")
        assert mine.encode() in dex and SHIPPED.encode() not in dex
        assert _dex_ok(dex)
        assert z.read("AndroidManifest.xml") == b"manifest"


def test_personalize_refuses_length_change_or_missing_string(tmp_path):
    apk = _apk(tmp_path)
    with pytest.raises(ValueError):
        personalize(apk, {SHIPPED: "short"})
    with pytest.raises(ValueError):
        personalize(apk, {"msd_live_sk_" + "0" * 32: "msd_live_sk_" + "1" * 32})


def test_seeded_task_serves_a_personal_apk_per_learner(
    client: TestClient, auth_headers, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "target_apk_path", _apk(tmp_path))
    monkeypatch.setattr(settings, "tasks_dir", Path(__file__).resolve().parents[2] / "tasks")
    _seed_task()  # 001
    names = [a["path"] for a in client.get("/tasks/001-find-hardcoded-secret/artifacts", headers=auth_headers).json()]
    assert PERSONAL_APK_NAME in names
    r = client.get(f"/tasks/001-find-hardcoded-secret/artifacts/{PERSONAL_APK_NAME}", headers=auth_headers)
    assert r.status_code == 200 and r.content[:2] == b"PK"
    dex = zipfile.ZipFile(io.BytesIO(r.content)).read("classes.dex")
    assert SHIPPED.encode() not in dex and b"msd_live_sk_" in dex
