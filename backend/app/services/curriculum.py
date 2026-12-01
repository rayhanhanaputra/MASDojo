"""The curriculum's engagement story and module chapters (tasks/curriculum.yaml)."""

from __future__ import annotations

from pathlib import Path

import yaml
from loguru import logger

from app.core.config import settings


def load_curriculum() -> dict:
    """{"engagement": {title, story}, "modules": [{id, name, story, tasks}]}; empty if absent."""
    path = Path(settings.tasks_dir) / "curriculum.yaml"
    try:
        doc = yaml.safe_load(path.read_text()) or {}
    except (OSError, yaml.YAMLError) as exc:
        logger.debug("no curriculum.yaml ({})", exc)
        return {"engagement": {}, "modules": []}
    eng = doc.get("engagement") or {}
    return {
        "engagement": {"title": str(eng.get("title", "")), "story": " ".join(str(eng.get("story", "")).split())},
        "modules": [
            {
                "id": str(m["id"]),
                "name": str(m.get("name", "")),
                "story": " ".join(str(m.get("story", "")).split()),
                "tasks": [str(t) for t in m.get("tasks") or []],
                "beats": {str(k): " ".join(str(v).split()) for k, v in (m.get("beats") or {}).items()},
            }
            for m in doc.get("modules") or []
            if "id" in m
        ],
    }


def chapter_for(task_id: str) -> dict | None:
    """{number, name, story, beat} for the phase a task belongs to."""
    path = Path(settings.tasks_dir) / "curriculum.yaml"
    try:
        doc = yaml.safe_load(path.read_text()) or {}
    except (OSError, yaml.YAMLError):
        return None
    for m in doc.get("modules") or []:
        if task_id in (m.get("tasks") or []):
            beat = (m.get("beats") or {}).get(task_id, "")
            return {
                "number": str(m.get("id", "")),
                "name": str(m.get("name", "")),
                "story": " ".join(str(m.get("story", "")).split()),
                "beat": " ".join(str(beat).split()),
            }
    return None
