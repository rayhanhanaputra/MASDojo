"""The curriculum's engagement story and module chapters (tasks/curriculum.yaml)."""

from __future__ import annotations

from pathlib import Path

import yaml
from loguru import logger

from app.core.config import settings


def load_curriculum() -> dict:
    """{"engagement": {title, story}, "modules": [{id, name, story}]}; empty if absent."""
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
            {"id": str(m["id"]), "name": str(m.get("name", "")), "story": " ".join(str(m.get("story", "")).split())}
            for m in doc.get("modules") or []
            if "id" in m
        ],
    }
