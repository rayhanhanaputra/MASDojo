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
            task_id="03-find-hardcoded-secret",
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


# ── Shareable certificates (no file handling for the learner or the reader) ──


def test_certificate_issue_view_and_revoke(client: TestClient, auth_headers):
    sid = _finished_submission(client, auth_headers)
    issued = client.post(f"/submissions/{sid}/certificate", headers=auth_headers)
    assert issued.status_code == 200
    link = issued.json()
    assert link["path"] == f"/verify/{link['id']}"
    # Idempotent: asking again returns the same link.
    assert client.post(f"/submissions/{sid}/certificate", headers=auth_headers).json() == link
    assert client.get(f"/submissions/{sid}/certificate", headers=auth_headers).json() == link

    # Anyone with the link sees a verified certificate, no account needed.
    r = client.get(f"/proof/certificates/{link['id']}")
    assert r.status_code == 200
    assert r.headers["x-robots-tag"] == "noindex"
    view = r.json()
    assert view["valid"] is True and view["passed"] is True
    assert view["learner"] == "Learner"
    assert view["task"]["method"] == "Runtime hook verified on a live device"
    assert [e["label"] for e in view["evidence"]] == [
        "baseline logcat (no hook)",
        "logcat after your hook",
    ]
    # Device logs can hold task answers: never published, only their hashes.
    body = json.dumps(view)
    assert "MASDOJO_UNLOCK" not in body and "Java.perform" not in body
    assert all(len(e["sha256"]) == 64 for e in view["evidence"])

    # Revoking kills the public link at once.
    assert client.delete(f"/submissions/{sid}/certificate", headers=auth_headers).status_code == 204
    assert client.get(f"/proof/certificates/{link['id']}").status_code == 404
    assert client.get(f"/submissions/{sid}/certificate", headers=auth_headers).status_code == 404


def test_certificate_detects_a_tampered_stored_document(client: TestClient, auth_headers):
    from app.models.certificate import Certificate

    sid = _finished_submission(client, auth_headers)
    cid = client.post(f"/submissions/{sid}/certificate", headers=auth_headers).json()["id"]
    with SessionLocal() as db:
        cert = db.get(Certificate, cid)
        doc = copy.deepcopy(cert.document)
        doc["proof"]["learner"]["display_name"] = "Someone Else"
        cert.document = doc
        db.commit()
    view = client.get(f"/proof/certificates/{cid}").json()
    assert view["valid"] is False
    assert "altered" in view["reason"]


def _extra_submission(client, headers, status="passed", ai=False) -> int:
    """Another finished submission for the already-seeded task."""
    uid = client.get("/auth/me", headers=headers).json()["id"]
    with SessionLocal() as db:
        s = Submission(
            user_id=uid, task_id="03-find-hardcoded-secret", success_type="flag",
            payload={"flag": "x"}, status=status, ai_generated=ai, score=100,
        )
        db.add(s)
        db.commit()
        return s.id


def test_certificate_rules(client: TestClient, auth_headers, monkeypatch):
    failed = _finished_submission(client, auth_headers, status="failed")
    assert client.post(f"/submissions/{failed}/certificate", headers=auth_headers).status_code == 409

    ai_id = _extra_submission(client, auth_headers, ai=True)
    assert client.post(f"/submissions/{ai_id}/certificate", headers=auth_headers).status_code == 409

    passed = _extra_submission(client, auth_headers)
    assert client.post(f"/submissions/{passed}/certificate").status_code == 401
    client.post(
        "/auth/register",
        json={"email": "other@example.com", "display_name": "O", "password": "password123"},
    )
    tok = client.post(
        "/auth/login", json={"email": "other@example.com", "password": "password123"}
    ).json()["access_token"]
    other = {"Authorization": f"Bearer {tok}"}
    assert client.post(f"/submissions/{passed}/certificate", headers=other).status_code == 404

    # Unknown, malformed, and over-long ids never reach the database lookup.
    assert client.get("/proof/certificates/doesnotexist").status_code == 404
    assert client.get("/proof/certificates/bad!id%20here").status_code == 422
    assert client.get("/proof/certificates/" + "a" * 40).status_code == 422

    # A solo instance holds its own key on the learner's machine: no certificates.
    from app.services import instance_config

    monkeypatch.setattr(instance_config, "effective_solo_mode", lambda db: True)
    assert client.post(f"/submissions/{passed}/certificate", headers=auth_headers).status_code == 403
