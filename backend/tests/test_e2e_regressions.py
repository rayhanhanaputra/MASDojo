"""Regressions for bugs found by the live end-to-end pass (2026-11)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.security import create_stream_token
from app.db.session import SessionLocal
from app.models.user import User

from tests.test_api import _seed_task


def _me_id(client: TestClient, headers: dict[str, str]) -> int:
    return client.get("/auth/me", headers=headers).json()["id"]


def test_stream_token_is_not_a_bearer_token(client: TestClient, auth_headers):
    # The SSE token travels in the URL (logs, history); it must only open its
    # own stream, never the rest of the API.
    uid = _me_id(client, auth_headers)
    stream_tok = create_stream_token(uid, 1)
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {stream_tok}"})
    assert r.status_code == 401
    assert (
        client.get("/submissions", headers={"Authorization": f"Bearer {stream_tok}"}).status_code
        == 401
    )


def test_deactivated_user_cannot_log_in(client: TestClient, auth_headers):
    uid = _me_id(client, auth_headers)
    with SessionLocal() as db:
        db.get(User, uid).is_active = False
        db.commit()
    creds = {"email": "learner@example.com", "password": "password123"}
    assert client.post("/auth/login", json=creds).status_code == 401
    form = {"username": creds["email"], "password": creds["password"]}
    assert client.post("/auth/token", data=form).status_code == 401


def test_oversized_submission_payload_rejected(client: TestClient, auth_headers, monkeypatch):
    _seed_task()
    monkeypatch.setattr("app.api.submissions.enqueue_grading_job", lambda *a, **k: "job-never")
    huge = {"payload": {"value": "A" * (300 * 1024)}}
    r = client.post("/submissions/001-find-hardcoded-secret", json=huge, headers=auth_headers)
    assert r.status_code == 422


def test_lab_session_for_unknown_task_is_404(client: TestClient, auth_headers):
    r = client.post("/lab/sessions", json={"task_id": "does-not-exist"}, headers=auth_headers)
    assert r.status_code in (403, 404)  # 403 if the lab is disabled in this config
