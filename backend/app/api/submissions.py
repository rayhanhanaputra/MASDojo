"""Submission routes: submit a solution, poll its grade, list history."""

from __future__ import annotations

import base64
import json
import time
from collections.abc import Iterator
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import JSONResponse, StreamingResponse
from loguru import logger
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import create_stream_token, decode_access_token
from app.db.session import SessionLocal, get_db
from app.models.progress import Progress
from app.models.submission import (
    STATUS_ERROR,
    STATUS_FAILED,
    STATUS_PASSED,
    STATUS_QUEUED,
    Submission,
)
from app.models.task import Task
from app.models.user import User
from app.schemas.submission import SubmissionPublic, SubmitRequest
from app.services import instance_config
from app.services import proof as proof_service
from app.services.queue import enqueue_grading_job, get_redis

router = APIRouter(prefix="/submissions", tags=["submissions"])

# Required payload field per success type.
_REQUIRED_FIELD = {
    "flag": "flag",
    "static_assert": "value",
    "frida_assert": "script",
    "network_assert": None,  # interaction observed live; payload optional
    "patch_assert": None,  # submitted as an uploaded APK, not a JSON payload
}

# Max size for an uploaded patched APK (the training target is a few MB).
_MAX_APK_BYTES = 64 * 1024 * 1024


def _validate_payload(success_type: str, payload: dict) -> None:
    field = _REQUIRED_FIELD.get(success_type)
    if field is None:
        return
    value = payload.get(field)
    if not isinstance(value, str) or not value.strip():
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"submission for '{success_type}' requires a non-empty '{field}' string",
        )


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _enqueue_submission(
    db: Session, user: User, task: Task, payload: dict, apk_b64: str | None = None
) -> Submission:
    """Create a queued submission, bump the user's attempt counters, and enqueue
    the grading job (optionally carrying an uploaded APK). Shared by the JSON and
    APK-upload submit paths."""
    submission = Submission(
        user_id=user.id,
        task_id=task.id,
        success_type=task.success_type,
        payload=payload,
        status=STATUS_QUEUED,
    )
    db.add(submission)

    progress = db.scalar(
        select(Progress).where(Progress.user_id == user.id, Progress.task_id == task.id)
    )
    now = _now()
    if progress is None:
        db.add(
            Progress(
                user_id=user.id,
                task_id=task.id,
                domain=task.domain,
                difficulty=task.difficulty,
                attempts=1,
                first_attempt_at=now,
                last_attempt_at=now,
            )
        )
    else:
        progress.attempts += 1
        progress.last_attempt_at = now
        if progress.first_attempt_at is None:
            progress.first_attempt_at = now

    db.flush()  # assign submission.id
    submission.job_id = enqueue_grading_job(
        submission.id,
        task.id,
        task.package_path,
        instance_config.get_config(db).grading_job_timeout_sec,
        apk_b64=apk_b64,
    )
    db.commit()
    db.refresh(submission)
    return submission


@router.post("/{task_id}", response_model=SubmissionPublic, status_code=status.HTTP_202_ACCEPTED)
def submit(
    task_id: str,
    body: SubmitRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Submission:
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    if task.grader_status != "implemented":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This task's grader is not implemented yet (scaffolded task).",
        )

    if task.success_type == "patch_assert":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"This task is graded from an uploaded APK — POST your patched, re-signed "
            f"build to /submissions/{task_id}/apk.",
        )
    _validate_payload(task.success_type, body.payload)
    submission = _enqueue_submission(db, user, task, body.payload)
    logger.info("user {} submitted task {} (submission {})", user.id, task_id, submission.id)
    return submission


@router.post(
    "/{task_id}/apk", response_model=SubmissionPublic, status_code=status.HTTP_202_ACCEPTED
)
async def submit_apk(
    task_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Submission:
    """Submit a patched, re-signed APK for a `patch_assert` task (e.g. 012).

    The runner installs the uploaded build and verifies it unlocks the gated path
    at runtime — proof the learner actually performed the patch/rebuild/resign,
    not just recovered a value statically."""
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    if task.grader_status != "implemented":
        raise HTTPException(status.HTTP_409_CONFLICT, "This task's grader is not implemented yet.")
    if task.success_type != "patch_assert":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "This task does not accept an APK submission."
        )
    data = await file.read()
    return _accept_apk(db, user, task, data, file.filename or "patched.apk")


def _accept_apk(db: Session, user: User, task: Task, data: bytes, filename: str) -> Submission:
    if len(data) > _MAX_APK_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "APK is too large.")
    if data[:2] != b"PK":
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "That doesn't look like an APK (not a ZIP archive).",
        )
    submission = _enqueue_submission(
        db,
        user,
        task,
        {"filename": filename, "size": len(data)},
        apk_b64=base64.b64encode(data).decode(),
    )
    logger.info("user {} submitted APK for task {} (submission {})", user.id, task.id, submission.id)
    return submission


class LabFileSubmit(BaseModel):
    path: str


@router.post(
    "/{task_id}/apk-from-lab", response_model=SubmissionPublic, status_code=status.HTTP_202_ACCEPTED
)
def submit_apk_from_lab(
    task_id: str,
    body: LabFileSubmit,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Submission:
    """Submit an APK the learner built in their lab terminal (path in the task workspace)."""
    from app.api.lab import workspace_container
    from app.services import lab_session, lab_workspace

    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    if task.success_type != "patch_assert" or task.grader_status != "implemented":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This task does not accept an APK submission.")
    sess = lab_session.get_active(db, user)
    container = workspace_container(sess, db) if sess is not None and sess.task_id == task_id else None
    if not container:
        raise HTTPException(status.HTTP_409_CONFLICT, "launch the lab for this task first")
    try:
        data = lab_workspace.read_file(container, user.id, task_id, body.path, _MAX_APK_BYTES)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "APK is too large.") from exc
    return _accept_apk(db, user, task, data, body.path.rsplit("/", 1)[-1])


@router.post(
    "/{task_id}/script-from-lab", response_model=SubmissionPublic, status_code=status.HTTP_202_ACCEPTED
)
def submit_script_from_lab(
    task_id: str,
    body: LabFileSubmit,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Submission:
    """Grade a Frida script the learner saved in their lab workspace (no pasting)."""
    from app.api.lab import workspace_container
    from app.services import lab_session, lab_workspace

    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    if task.success_type != "frida_assert" or task.grader_status != "implemented":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This task does not take a script.")
    sess = lab_session.get_active(db, user)
    container = workspace_container(sess, db) if sess is not None and sess.task_id == task_id else None
    if not container:
        raise HTTPException(status.HTTP_409_CONFLICT, "launch the lab for this task first")
    try:
        data = lab_workspace.read_file(container, user.id, task_id, body.path, 256 * 1024)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "That script is larger than 256 KB.") from exc
    script = data.decode("utf-8", "replace").strip()
    if not script:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"{body.path} is empty.")
    payload = {"script": script, "file": body.path}
    _validate_payload(task.success_type, payload)
    submission = _enqueue_submission(db, user, task, payload)
    logger.info("user {} submitted {} from the lab for {} (submission {})", user.id, body.path, task_id, submission.id)
    return submission


@router.get("/{submission_id}", response_model=SubmissionPublic)
def get_submission(
    submission_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Submission:
    submission = db.get(Submission, submission_id)
    if not submission or submission.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Submission not found")
    return submission


@router.get("/{submission_id}/proof")
def download_proof(
    submission_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> JSONResponse:
    """The signed, portable proof-of-technique for a finished submission."""
    submission = db.get(Submission, submission_id)
    if not submission or submission.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Submission not found")
    if submission.status not in (STATUS_PASSED, STATUS_FAILED):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A proof is available once grading has finished."
        )
    doc = proof_service.build_proof(db, submission)
    name = f"masdojo-proof-{submission.task_id}-{submission.id}.json"
    return JSONResponse(doc, headers={"Content-Disposition": f'attachment; filename="{name}"'})


def _owned_certifiable(submission_id: int, db: Session, user: User) -> Submission:
    """The caller's own submission, on an instance where certificates mean something.

    A solo instance runs on the learner's own machine and holds its own signing
    key, so a certificate from it proves nothing to anyone else: refuse there.
    """
    if instance_config.effective_solo_mode(db):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Certificates are issued by a hosted MASDojo instance, not in solo mode.",
        )
    submission = db.get(Submission, submission_id)
    if not submission or submission.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Submission not found")
    return submission


def _certificate_link(cert) -> dict[str, str]:
    return {"id": cert.id, "path": f"/verify/{cert.id}"}


@router.get("/{submission_id}/certificate")
def get_certificate(
    submission_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, str]:
    """The submission's existing certificate link, if one was issued."""
    from app.models.certificate import Certificate

    _owned_certifiable(submission_id, db, user)
    cert = db.query(Certificate).filter_by(submission_id=submission_id).one_or_none()
    if cert is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No certificate issued yet")
    return _certificate_link(cert)


@router.post("/{submission_id}/certificate")
def issue_certificate(
    submission_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Issue a shareable certificate for a passed submission (idempotent)."""
    submission = _owned_certifiable(submission_id, db, user)
    try:
        cert = proof_service.issue_certificate(db, submission)
    except proof_service.CertificateError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    logger.info("certificate {} issued for submission {}", cert.id, submission_id)
    return _certificate_link(cert)


@router.delete("/{submission_id}/certificate", status_code=status.HTTP_204_NO_CONTENT)
def revoke_certificate(
    submission_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    """Revoke the certificate: its public link stops working immediately."""
    from app.models.certificate import Certificate

    _owned_certifiable(submission_id, db, user)
    cert = db.query(Certificate).filter_by(submission_id=submission_id).one_or_none()
    if cert is not None:
        db.delete(cert)
        db.commit()
        logger.info("certificate {} revoked for submission {}", cert.id, submission_id)


@router.get("/{submission_id}/stream-token")
def stream_token(
    submission_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Mint a short-lived, stream-scoped token for the SSE endpoint."""
    submission = db.get(Submission, submission_id)
    if not submission or submission.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Submission not found")
    return {"token": create_stream_token(user.id, submission_id)}


_TERMINAL = {STATUS_PASSED, STATUS_FAILED, STATUS_ERROR}


@router.get("/{submission_id}/stream")
def stream_grading_events(
    submission_id: int,
    token: str = Query(..., description="stream-scoped token from /stream-token"),
) -> StreamingResponse:
    """Server-Sent Events stream of live grading steps for a submission.

    Auth and ownership are resolved up front in a short-lived session that closes
    before streaming begins — the generator never holds a pooled DB connection.
    Replays already-emitted steps, then follows Redis pub/sub until the verdict;
    if the submission already finished it emits a synthetic done and closes.
    """
    payload = decode_access_token(token, scope="stream")
    if not payload or payload.get("sid") != submission_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid stream token")
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid stream token")

    # Resolve ownership + active user in a session that closes immediately.
    with SessionLocal() as db:
        user = db.get(User, user_id)
        submission = db.get(Submission, submission_id)
        if user is None or not user.is_active:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid stream token")
        if not submission or submission.user_id != user_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Submission not found")
        already_terminal = submission.status in _TERMINAL
        job_timeout = instance_config.get_config(db).grading_job_timeout_sec

    channel = f"masdojo:events:{submission_id}"
    replay_key = f"masdojo:eventlog:{submission_id}"

    def _is_done(raw: str) -> bool:
        try:
            return json.loads(raw).get("level") == "done"
        except (ValueError, TypeError):
            return False

    def event_gen() -> Iterator[str]:
        client = get_redis()
        saw_done = False
        for raw in client.lrange(replay_key, 0, -1):
            yield f"data: {raw}\n\n"
            if _is_done(raw):
                saw_done = True
                return
        # If the job already finished and the done marker wasn't in the replay
        # (lost/expired), synthesize one so the client closes instead of idling.
        if already_terminal and not saw_done:
            yield 'data: {"level":"done","phase":"done","msg":"grading complete"}\n\n'
            return

        pubsub = client.pubsub()
        pubsub.subscribe(channel)
        deadline = time.time() + job_timeout + 30
        try:
            while time.time() < deadline:
                msg = pubsub.get_message(timeout=1.0, ignore_subscribe_messages=True)
                if msg is None:
                    yield ": keep-alive\n\n"  # heartbeat
                    continue
                raw = msg["data"]
                yield f"data: {raw}\n\n"
                if _is_done(raw):
                    return
        finally:
            try:
                pubsub.close()
            except Exception:  # noqa: BLE001
                pass

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("", response_model=list[SubmissionPublic])
def list_submissions(
    task_id: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Submission]:
    stmt = select(Submission).where(Submission.user_id == user.id)
    if task_id:
        stmt = stmt.where(Submission.task_id == task_id)
    stmt = stmt.order_by(Submission.created_at.desc())
    return list(db.scalars(stmt).all())
