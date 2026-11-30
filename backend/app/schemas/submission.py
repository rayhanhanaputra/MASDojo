"""Submission request/response models."""

from __future__ import annotations

import json
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Generous for a Frida script, small enough that one request can't park
# megabytes in Postgres + the Redis job queue (patched APKs use /apk instead).
MAX_PAYLOAD_BYTES = 256 * 1024


class SubmitRequest(BaseModel):
    """The learner's submission payload. Shape depends on the task success_type:

    - flag / static_assert: {"flag": "..."} or {"value": "..."}
    - frida_assert:         {"script": "<frida js>"}
    - network_assert:       {"value": "..."}  (the intercepted value; interaction also observed live)
    """

    payload: dict = Field(default_factory=dict)

    @field_validator("payload")
    @classmethod
    def _bounded(cls, v: dict) -> dict:
        if len(json.dumps(v, ensure_ascii=False).encode()) > MAX_PAYLOAD_BYTES:
            raise ValueError(f"payload exceeds {MAX_PAYLOAD_BYTES // 1024} KB")
        return v


class CheckResult(BaseModel):
    name: str
    passed: bool
    detail: str = ""


class EvidenceItem(BaseModel):
    """One structured proof artifact backing the verdict (log, trace, timeline)."""

    label: str
    kind: str
    content: str


class SubmissionPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: str
    success_type: str
    status: str
    evidence: str
    checks: list[CheckResult]
    evidence_bundle: list[EvidenceItem] = []
    score: int
    ai_generated: bool = False
    error: str | None = None
    job_id: str | None = None
    created_at: datetime
    completed_at: datetime | None = None
