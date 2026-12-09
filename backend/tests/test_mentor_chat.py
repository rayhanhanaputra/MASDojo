"""Mentor chat: free text is routed by the model to the same mentor actions the
preset cards run, with the same gates."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import app.api.mentor as mentor_api
from app.db.session import SessionLocal
from app.models.submission import Submission
from app.models.task import Task
from app.services.ai import mentor_chat
from app.services.ai.provider import AIProvider, ChatMessage


class _Scripted(AIProvider):
    """Returns queued answers in order and records what it was sent."""

    name = "openai"

    def __init__(self, *answers: str):
        self.answers = list(answers)
        self.calls: list[list[ChatMessage]] = []

    def validate_key(self) -> bool:
        return True

    def complete(self, system, messages, *, max_tokens=600, temperature=0.3) -> str:
        self.calls.append(list(messages))
        return self.answers.pop(0)


def _seed_task():
    with SessionLocal() as db:
        db.add(
            Task(
                id="t-chat",
                title="T",
                module="1",
                order_index=1,
                domain="static-re",
                masvs=[],
                mastg_refs=[],
                difficulty=2,
                prereqs=[],
                objective="Recover the key.",
                success_type="static_assert",
                submission_schema={"value": "string"},
                hints={},
                is_reference=False,
                grader_status="implemented",
                package_path="tasks/t-chat",
            )
        )
        db.commit()


@pytest.fixture
def provider(monkeypatch):
    holder: dict[str, _Scripted] = {}

    def use(*answers: str) -> _Scripted:
        holder["p"] = _Scripted(*answers)
        return holder["p"]

    monkeypatch.setattr(mentor_api.key_manager, "get_provider", lambda db, user: holder["p"])
    monkeypatch.setattr(mentor_api, "enforce_mentor_rate_limit", lambda uid, limit: None)
    monkeypatch.setattr(mentor_api, "enqueue_grading_job", lambda sid, tid, pkg, timeout: "job-1")
    monkeypatch.setattr(mentor_api, "_terminal", lambda db, user, task_id: "$ jadx app.apk\nERROR - bad zip\n")
    _seed_task()
    return use


def _say(client, headers, text, **extra):
    body = {"task_id": "t-chat", "messages": [{"role": "user", "content": text}], **extra}
    return client.post("/mentor/chat", json=body, headers=headers)


def test_plain_question_gets_a_reply(client: TestClient, auth_headers, provider):
    provider(json.dumps({"reply": "jadx turns dex into Java.", "tool": None, "args": {}}))
    r = _say(client, auth_headers, "what does jadx do?")
    assert r.status_code == 200
    assert r.json() == {"reply": "jadx turns dex into Java.", "card": None, "read_terminal": False}


def test_non_json_answer_degrades_to_text(client: TestClient, auth_headers, provider):
    provider("Just look at BuildConfig.")
    r = _say(client, auth_headers, "hmm")
    assert r.json()["reply"] == "Just look at BuildConfig."
    assert r.json()["card"] is None


def test_chat_can_let_the_ai_try(client: TestClient, auth_headers, provider):
    provider(
        '```json\n{"reply": "Okay, my turn.", "tool": "ai_attempt", "args": {}}\n```',
        "msd_live_sk_guess",
    )
    r = _say(client, auth_headers, "coba kamu kerjain dong")
    card = r.json()["card"]
    assert card["type"] == "ai_attempt" and card["candidate"] == "msd_live_sk_guess"
    with SessionLocal() as db:
        assert db.get(Submission, card["submission_id"]).ai_generated is True


def test_chat_hint_uses_the_tiered_hint(client: TestClient, auth_headers, provider):
    provider(json.dumps({"reply": "", "tool": "hint", "args": {}}), "Think about build-time constants.")
    card = _say(client, auth_headers, "give me a hint").json()["card"]
    assert card["type"] == "hint" and card["tier"] == 1
    assert card["content"] == "Think about build-time constants."


def test_review_stays_locked_until_passed(client: TestClient, auth_headers, provider):
    provider(json.dumps({"reply": "", "tool": "review", "args": {}}))
    card = _say(client, auth_headers, "review my work").json()["card"]
    assert card["type"] == "notice" and "after you pass" in card["content"]


def test_read_terminal_feeds_output_back(client: TestClient, auth_headers, provider):
    p = provider(
        json.dumps({"reply": "", "tool": "read_terminal", "args": {}}),
        json.dumps({"reply": "jadx says the zip is bad: re-pull the APK.", "tool": None, "args": {}}),
    )
    body = _say(client, auth_headers, "why did my command fail?").json()
    assert body["read_terminal"] is True
    assert "re-pull" in body["reply"]
    assert "ERROR - bad zip" in p.calls[1][-1].content


def test_preset_action_skips_routing(client: TestClient, auth_headers, provider):
    p = provider("It builds an AES key from a constant.")
    r = client.post(
        "/mentor/chat",
        json={"task_id": "t-chat", "messages": [], "action": {"tool": "explain", "args": {"snippet": "new SecretKeySpec(k)"}}},
        headers=auth_headers,
    )
    assert r.json()["card"] == {
        "type": "explain",
        "content": "It builds an AES key from a constant.",
        "tier": None,
        "is_solution": False,
        "submission_id": None,
        "field": None,
        "candidate": None,
    }
    assert len(p.calls) == 1


def test_parse_ignores_unknown_tools():
    assert mentor_chat.parse('{"reply": "hi", "tool": "rm_rf", "args": {}}') == ("hi", None, {})
