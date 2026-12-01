"""Task catalog routes: list, detail, gated hint reveal, and challenge files."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user, has_min_role
from app.core.config import settings
from app.core.seeds import derive_seed, generate_challenge
from app.db.session import get_db
from app.models.hint_usage import HintUsage
from app.models.progress import Progress
from app.models.task import Task
from app.models.user import User
from app.schemas.mentor import HintResponse
from app.schemas.task import ArtifactEntry, TaskDetail, TaskSummary
from app.services.personal_apk import PERSONAL_APK_NAME, personalize

router = APIRouter(prefix="/tasks", tags=["tasks"])

# A learner may unlock the full solution after this many failed attempts even
# without walking every hint tier first.
SOLUTION_ATTEMPT_THRESHOLD = 3
HINT_KEYS = {1: "h1", 2: "h2", 3: "h3", 4: "solution"}


def _hint_count(task: Task) -> int:
    return sum(1 for k in ("h1", "h2", "h3") if task.hints.get(k))


@router.get("", response_model=list[TaskSummary])
def list_tasks(
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> list[Task]:
    stmt = select(Task).order_by(Task.module, Task.order_index, Task.id)
    # Learners only see published tasks; instructors/admins (and solo) see all.
    if not has_min_role(user, "instructor"):
        stmt = stmt.where(Task.is_published.is_(True))
    return list(db.scalars(stmt).all())


@router.get("/{task_id}", response_model=TaskDetail)
def get_task(
    task_id: str,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> TaskDetail:
    task = db.get(Task, task_id)
    if not task or (not task.is_published and not has_min_role(user, "instructor")):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    progress = (
        db.scalar(select(Progress).where(Progress.user_id == user.id, Progress.task_id == task_id))
        if user is not None
        else None
    )
    return TaskDetail(
        **{c.name: getattr(task, c.name) for c in Task.__table__.columns if c.name != "hints"},
        hint_count=_hint_count(task),
        hint_tier_used=min(progress.max_hint_tier, 3) if progress else 0,
    )


def _task_dir(task_id: str) -> Path:
    return (Path(settings.tasks_dir) / task_id).resolve()


def _artifacts_root(task_id: str) -> Path:
    """The task's committed challenge files. Only `artifacts/` is ever served —
    never grader/, challenge/, frida/, hints/ (those are the answer key)."""
    return (_task_dir(task_id) / "artifacts").resolve()


def _seeded_spec(task_id: str, user_id: int) -> dict | None:
    return generate_challenge(_task_dir(task_id), derive_seed(user_id, task_id))


def _seeded_files(spec: dict | None) -> dict[str, str] | None:
    """This learner's generated challenge files, or None if the task is static.

    For a seeded task the artifact content is unique per learner, so a value
    lifted from one learner's files never solves another's."""
    if not spec:
        return None
    return {str(k): str(v) for k, v in (spec.get("files") or {}).items()}


def _personal_apk_available(spec: dict | None) -> bool:
    return bool(spec and spec.get("apk")) and Path(settings.target_apk_path).is_file()


@router.get("/{task_id}/artifacts", response_model=list[ArtifactEntry])
def list_artifacts(
    task_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ArtifactEntry]:
    """List the challenge files the learner can download/analyse for this task."""
    if not db.get(Task, task_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")

    spec = _seeded_spec(task_id, user.id)
    seeded = _seeded_files(spec)
    if seeded is not None:
        entries = [
            ArtifactEntry(path=path, size=len(content.encode()))
            for path, content in sorted(seeded.items())
        ]
        if _personal_apk_available(spec):
            size = Path(settings.target_apk_path).stat().st_size
            entries.append(ArtifactEntry(path=PERSONAL_APK_NAME, size=size))
        return entries

    root = _artifacts_root(task_id)
    if not root.is_dir():
        return []
    return [
        # `.as_posix()` so the served path is always URL-style ("res/values/x"),
        # never OS-dependent backslashes on a Windows host.
        ArtifactEntry(path=p.relative_to(root).as_posix(), size=p.stat().st_size)
        for p in sorted(root.rglob("*"))
        if p.is_file()
    ]


@router.get("/{task_id}/artifacts/{artifact_path:path}")
def get_artifact(
    task_id: str,
    artifact_path: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    """Serve one challenge file (per-learner generated for seeded tasks,
    otherwise confined to the task's artifacts/ directory)."""
    if not db.get(Task, task_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")

    spec = _seeded_spec(task_id, user.id)
    seeded = _seeded_files(spec)
    if seeded is not None and artifact_path == PERSONAL_APK_NAME and _personal_apk_available(spec):
        data = personalize(Path(settings.target_apk_path), spec["apk"]["replace"])
        return Response(
            content=data,
            media_type="application/vnd.android.package-archive",
            headers={"Content-Disposition": f'attachment; filename="{PERSONAL_APK_NAME}"'},
        )
    if seeded is not None:
        content = seeded.get(artifact_path)
        if content is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Artifact not found")
        return Response(content=content, media_type="text/plain; charset=utf-8")

    root = _artifacts_root(task_id)
    target = (root / artifact_path).resolve()
    # Path-traversal guard: the resolved target must stay inside artifacts/.
    if not (target == root or str(target).startswith(str(root) + os.sep)) or not target.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Artifact not found")
    return Response(content=target.read_bytes(), media_type="text/plain; charset=utf-8")


@router.get("/{task_id}/hints", response_model=list[HintResponse])
def revealed_hints(
    task_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[HintResponse]:
    """The hint tiers this learner already revealed (re-reading them is free)."""
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    progress = db.scalar(select(Progress).where(Progress.user_id == user.id, Progress.task_id == task_id))
    upto = min(progress.max_hint_tier, 3) if progress else 0
    return [
        HintResponse(tier=t, content=task.hints[HINT_KEYS[t]], source="static", is_solution=False)
        for t in range(1, upto + 1)
        if task.hints.get(HINT_KEYS[t])
    ]


@router.post("/{task_id}/hints/{tier}", response_model=HintResponse)
def reveal_hint(
    task_id: str,
    tier: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> HintResponse:
    """Reveal a static hint tier (1..3) or the gated solution (4)."""
    if tier not in HINT_KEYS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "tier must be 1, 2, 3, or 4")

    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")

    key = HINT_KEYS[tier]
    content = task.hints.get(key)
    if not content:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No hint available at tier {tier}")

    progress = db.scalar(
        select(Progress).where(Progress.user_id == user.id, Progress.task_id == task_id)
    )
    attempts = progress.attempts if progress else 0

    is_solution = tier == 4
    if is_solution:
        unlocked = (progress and progress.max_hint_tier >= 3) or attempts >= SOLUTION_ATTEMPT_THRESHOLD
        if not unlocked:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Solution is locked until you've used hint tier 3 or made "
                f"{SOLUTION_ATTEMPT_THRESHOLD} attempts.",
            )

    # Record the reveal and bump the learner's max tier for scoring.
    db.add(HintUsage(user_id=user.id, task_id=task_id, tier=tier, source="static"))
    if progress is None:
        progress = Progress(
            user_id=user.id,
            task_id=task_id,
            domain=task.domain,
            difficulty=task.difficulty,
            max_hint_tier=tier,
        )
        db.add(progress)
    else:
        progress.max_hint_tier = max(progress.max_hint_tier, tier)
    db.commit()

    return HintResponse(tier=tier, content=content, source="static", is_solution=is_solution)
