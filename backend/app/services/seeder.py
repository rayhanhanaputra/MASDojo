"""Load task packages from the `tasks/` directory into the database.

Idempotent: re-running upserts each task by id. Hint markdown is read from each
package's `hints/` directory and stored on the row so the API can serve hints
without filesystem access at request time. Solutions are stored too but gated by
the API (never returned before tier 3 / N failed attempts).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from loguru import logger
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.task import Task

HINT_FILES = {1: "h1.md", 2: "h2.md", 3: "h3.md", 4: "solution.md"}

# Presentation fields an instructor may override in-app. When a task is
# instructor_edited, the seeder leaves these alone on re-seed and refreshes only
# the technical fields owned by the package on disk.
_INSTRUCTOR_OWNED = frozenset(
    {"title", "module", "order_index", "difficulty", "time_estimate_min", "objective", "hints"}
)


def _read_hints(package: Path) -> dict[str, str]:
    """Read available hint tiers from a package's hints/ directory."""
    hints: dict[str, str] = {}
    hint_dir = package / "hints"
    for tier, filename in HINT_FILES.items():
        path = hint_dir / filename
        if path.is_file():
            key = "solution" if tier == 4 else f"h{tier}"
            hints[key] = path.read_text(encoding="utf-8").strip()
    return hints


def _grader_status(package: Path, declared: str | None) -> str:
    """Decide whether a task's grader is implemented or a TODO scaffold."""
    if declared in {"implemented", "todo"}:
        return declared
    grade_py = package / "grader" / "grade.py"
    if grade_py.is_file():
        text = grade_py.read_text(encoding="utf-8")
        # A scaffolded grader is marked with a TODO sentinel.
        return "todo" if "TODO: implement grader" in text else "implemented"
    return "todo"


def _load_one(meta: dict[str, Any], package: Path, tasks_root: Path) -> dict[str, Any]:
    rel = package.relative_to(tasks_root.parent)
    return {
        "id": meta["id"],
        "title": meta.get("title", meta["id"]),
        "module": str(meta.get("module", "0")),
        "order_index": int(meta.get("order_index", 0)),
        "domain": meta.get("domain", "foundations"),
        "masvs": list(meta.get("masvs", [])),
        "mastg_refs": list(meta.get("mastg_refs", [])),
        "difficulty": int(meta.get("difficulty", 1)),
        "prereqs": list(meta.get("prereqs", [])),
        "objective": meta.get("objective", ""),
        "success_type": meta["success_type"],
        "submission_schema": dict(meta.get("submission_schema", {})),
        "time_estimate_min": int(meta.get("time_estimate_min", 20)),
        "hints": _read_hints(package),
        "is_reference": bool(meta.get("is_reference", False)),
        "grader_status": _grader_status(package, meta.get("grader_status")),
        "package_path": str(rel),
        # Seeded-from-disk tasks are always "package" source; this never
        # overwrites an authored task (those have no on-disk package to seed).
        "source": "package",
    }


def discover_packages(tasks_root: Path) -> list[Path]:
    """Return every task package (dir containing task.yaml), excluding _template."""
    packages: list[Path] = []
    for yaml_path in sorted(tasks_root.glob("*/task.yaml")):
        if yaml_path.parent.name.startswith("_"):
            continue
        packages.append(yaml_path.parent)
    return packages


def seed(db: Session, tasks_root: Path) -> int:
    if not tasks_root.is_dir():
        logger.warning("tasks directory not found at {}; skipping seed", tasks_root)
        return 0

    count = 0
    for package in discover_packages(tasks_root):
        meta_path = package / "task.yaml"
        try:
            meta = yaml.safe_load(meta_path.read_text(encoding="utf-8")) or {}
            if "id" not in meta or "success_type" not in meta:
                logger.error("task {} missing required id/success_type; skipping", package.name)
                continue
            values = _load_one(meta, package, tasks_root)
        except Exception as exc:  # noqa: BLE001 - keep seeding other tasks
            logger.exception("failed to load task package {}: {}", package.name, exc)
            continue

        existing = db.get(Task, values["id"])
        if existing:
            # Preserve instructor edits: once a task is instructor_edited, keep
            # its presentation fields and re-seed only the technical ones owned
            # by the package on disk (grader, hints, schema, etc.).
            skip = _INSTRUCTOR_OWNED if existing.instructor_edited else frozenset()
            for key, val in values.items():
                if key in skip:
                    continue
                setattr(existing, key, val)
        else:
            db.add(Task(**values))
        count += 1

    db.commit()
    apply_renames(db, tasks_root)
    logger.info("seeded {} task(s) from {}", count, tasks_root)
    return count


def apply_renames(db: Session, tasks_root: Path) -> int:
    """Carry learners over to renamed tasks (tasks/renames.yaml, old: new).

    Every submission, hint reveal and lab session moves to the new id; progress
    moves too unless the learner already has progress on the new id (then the
    old row goes). The old task row is dropped. Idempotent."""
    from app.models.hint_usage import HintUsage
    from app.models.lab_session import LabSession
    from app.models.progress import Progress
    from app.models.submission import Submission

    path = tasks_root / "renames.yaml"
    if not path.is_file():
        return 0
    renames = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    moved = 0
    for old, new in renames.items():
        old, new = str(old), str(new)
        if db.get(Task, old) is None or db.get(Task, new) is None:
            continue
        for model in (Submission, HintUsage, LabSession):
            db.execute(update(model).where(model.task_id == old).values(task_id=new))
        taken = set(db.scalars(select(Progress.user_id).where(Progress.task_id == new)))
        if taken:
            db.execute(delete(Progress).where(Progress.task_id == old, Progress.user_id.in_(taken)))
        db.execute(update(Progress).where(Progress.task_id == old).values(task_id=new))
        db.execute(delete(Task).where(Task.id == old))
        moved += 1
        logger.info("task {} renamed to {}: learners carried over", old, new)
    db.commit()
    return moved


def run() -> None:
    from app.core.logging import configure_logging

    configure_logging()
    tasks_root = Path(settings.tasks_dir)
    with SessionLocal() as db:
        seed(db, tasks_root)


if __name__ == "__main__":
    run()
