"""Signed, portable proof-of-technique bundles."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from app.db.session import SessionLocal
from app.models.submission import Submission
from tests.test_api import _seed_task

REPO = Path(__file__).resolve().parents[2]


def _finished_submission(client, headers, status="passed") -> int:
    _seed_task()
    uid = client.get("/auth/me", headers=headers).json()["id"]
    with SessionLocal() as db:
        s = Submission(
            user_id=uid,
            task_id="001-find-hardcoded-secret",
            success_type="frida_assert",
            payload={"script": "Java.perform(function(){})"},
            status=status,
            evidence="Bypass verified live on the emulator.",
            checks=[{"name": "baseline locked", "passed": True, "detail": "denied"}],
            evidence_bundle=[
                {"label": "baseline logcat (no hook)", "kind": "log", "content": "MASDOJO_DENIED"},
                {"label": "logcat after your hook", "kind": "log", "content": "MASDOJO_UNLOCK:F"},
            ],
            score=100,
        )
        db.add(s)
        db.commit()
        return s.id


def test_proof_roundtrip_and_offline_cli(client: TestClient, auth_headers, tmp_path):
    sid = _finished_submission(client, auth_headers)
    r = client.get(f"/submissions/{sid}/proof", headers=auth_headers)
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"]
    doc = r.json()
    assert doc["proof"]["verdict"]["status"] == "passed"
    assert len(doc["proof"]["evidence_bundle"]) == 2
    # The raw script is bound by hash, never embedded.
    assert "Java.perform" not in json.dumps(doc)

    v = client.post("/proof/verify", json=doc).json()
    assert v["valid"] is True and v["signed_by_this_instance"] is True
    pk = client.get("/proof/public-key").json()
    assert pk["key_id"] == doc["signature"]["key_id"]

    # The standalone verifier agrees, with and without pinning.
    f = tmp_path / "p.json"
    f.write_text(json.dumps(doc))
    cli = [sys.executable, str(REPO / "infra" / "verify_proof.py"), str(f)]
    assert subprocess.run(cli, capture_output=True).returncode == 0
    assert subprocess.run(cli + ["--key-id", pk["key_id"]], capture_output=True).returncode == 0
    assert subprocess.run(cli + ["--key-id", "0" * 16], capture_output=True).returncode == 1


def test_tampered_proofs_are_rejected(client: TestClient, auth_headers, tmp_path):
    sid = _finished_submission(client, auth_headers, status="failed")
    doc = client.get(f"/submissions/{sid}/proof", headers=auth_headers).json()

    flipped = copy.deepcopy(doc)
    flipped["proof"]["verdict"]["status"] = "passed"  # forge a pass
    assert client.post("/proof/verify", json=flipped).json()["valid"] is False

    evid = copy.deepcopy(doc)
    evid["proof"]["evidence_bundle"][1]["content"] = "MASDOJO_UNLOCK:FAKE"
    assert client.post("/proof/verify", json=evid).json()["valid"] is False

    for junk in ({}, {"proof": 1}, {"proof": {}, "signature": {"alg": "none"}}):
        assert client.post("/proof/verify", json=junk).json()["valid"] is False

    f = tmp_path / "t.json"
    f.write_text(json.dumps(flipped))
    cli = [sys.executable, str(REPO / "infra" / "verify_proof.py"), str(f)]
    assert subprocess.run(cli, capture_output=True).returncode == 1


def test_proof_is_owner_only_and_needs_a_finished_grade(client: TestClient, auth_headers):
    sid = _finished_submission(client, auth_headers, status="queued")
    assert client.get(f"/submissions/{sid}/proof", headers=auth_headers).status_code == 409
    assert client.get(f"/submissions/{sid}/proof").status_code == 401
    client.post(
        "/auth/register",
        json={"email": "other@example.com", "display_name": "O", "password": "password123"},
    )
    tok = client.post(
        "/auth/login", json={"email": "other@example.com", "password": "password123"}
    ).json()["access_token"]
    other = {"Authorization": f"Bearer {tok}"}
    assert client.get(f"/submissions/{sid}/proof", headers=other).status_code == 404
