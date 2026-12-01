"""Put a learner's task files into their lab terminal workspace.

Instead of handing the learner downloads, the lab terminal opens in
`~/<task-id>/` with everything this learner needs already there: their
generated challenge files and, for tasks that ship one, their personal APK.
Files are streamed into the container as a tar over `docker exec` (the backend
has the docker socket); nothing is mounted from the backend.
"""

from __future__ import annotations

import io
import subprocess
import tarfile
import time
from pathlib import Path

from loguru import logger

from app.core.config import settings
from app.services.personal_apk import PERSONAL_APK_NAME, personalize


def task_workdir(user_id: int, task_id: str) -> str:
    return f"/work/{int(user_id)}/{task_id}"


def _tar(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, data in files.items():
            name = name.lstrip("/")
            if not name or ".." in Path(name).parts:
                continue
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mtime = int(time.time())
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def collect(task_dir: Path, spec: dict | None) -> dict[str, bytes]:
    """This learner's files for a task (generated if seeded, else committed artifacts)."""
    out: dict[str, bytes] = {}
    if spec:
        for k, v in (spec.get("files") or {}).items():
            out[str(k)] = v.encode() if isinstance(v, str) else bytes(v)
        if spec.get("apk") and Path(settings.target_apk_path).is_file():
            try:
                out[PERSONAL_APK_NAME] = personalize(Path(settings.target_apk_path), spec["apk"]["replace"])
            except ValueError as exc:
                logger.warning("personal apk unavailable: {}", exc)
        return out
    root = task_dir / "artifacts"
    if root.is_dir():
        for p in sorted(root.rglob("*")):
            if p.is_file() and p.stat().st_size < 20 * 1024 * 1024:
                out[p.relative_to(root).as_posix()] = p.read_bytes()
    return out


def sync(container: str, user_id: int, task_id: str, files: dict[str, bytes]) -> bool:
    """Write files into <container>:/work/<uid>/<task>/ (existing learner files are kept)."""
    if not container:
        return False
    workdir = task_workdir(user_id, task_id)
    try:
        p = subprocess.run(
            ["docker", "exec", "-i", container, "sh", "-c", f"mkdir -p '{workdir}' && tar -x -C '{workdir}'"],
            input=_tar(files),
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("lab workspace sync failed: {}", exc)
        return False
    if p.returncode != 0:
        logger.warning("lab workspace sync failed: {}", p.stderr.decode(errors="replace")[:300])
        return False
    return True


def _safe_rel(rel: str, user_id: int, task_id: str, allow_root: bool = False) -> str:
    """A path relative to the task workspace, or ValueError if it could escape it."""
    rel = (rel or "").strip().strip("/") if allow_root else (rel or "").strip()
    if rel.startswith("~/"):
        rel = rel[2:]
    if rel == "~":
        rel = ""
    workdir = task_workdir(user_id, task_id)
    for prefix in (workdir + "/", task_id + "/"):
        if rel.startswith(prefix):
            rel = rel[len(prefix) :]
    parts = Path(rel).parts
    bad = rel.startswith("/") or ".." in parts or any(c in rel for c in "\0\n'")
    if bad or (not rel and not allow_root):
        raise ValueError("give a path inside your task workspace, e.g. dist/patched.apk")
    return rel


def list_dir(container: str, user_id: int, task_id: str, rel: str) -> list[dict]:
    """Entries of a folder in the workspace: name, type (dir/file/link), size, mtime."""
    rel = _safe_rel(rel, user_id, task_id, allow_root=True)
    workdir = task_workdir(user_id, task_id)
    target = f"'{rel}'" if rel else "."
    p = subprocess.run(
        ["docker", "exec", container, "sh", "-c",
         f"mkdir -p '{workdir}' && cd '{workdir}' && test -d {target} && "
         f"find {target} -mindepth 1 -maxdepth 1 -printf '%y\\t%s\\t%T@\\t%f\\n' | head -2000"],
        capture_output=True, text=True, timeout=20, check=False,
    )
    if p.returncode != 0:
        raise FileNotFoundError(f"{rel or '~'}: no such folder")
    out = []
    for line in p.stdout.splitlines():
        parts = line.split("\t", 3)
        if len(parts) != 4:
            continue
        kind, size, mtime, name = parts
        out.append({
            "name": name,
            "type": {"d": "dir", "l": "link"}.get(kind, "file"),
            "size": int(size) if size.isdigit() else 0,
            "mtime": float(mtime) if mtime.replace(".", "", 1).isdigit() else 0.0,
        })
    out.sort(key=lambda e: (e["type"] != "dir", e["name"].lower()))
    return out


def read_file(container: str, user_id: int, task_id: str, rel: str, max_bytes: int) -> bytes:
    """Read one file from the learner's task workspace (viewer / "submit from the lab").

    `rel` is relative to the task workdir; anything escaping it is refused."""
    rel = _safe_rel(rel, user_id, task_id)
    workdir = task_workdir(user_id, task_id)
    p = subprocess.run(
        ["docker", "exec", container, "sh", "-c",
         f"cd '{workdir}' && test -f '{rel}' && head -c {int(max_bytes) + 1} '{rel}'"],
        capture_output=True,
        timeout=60,
        check=False,
    )
    if p.returncode != 0:
        raise FileNotFoundError(f"{rel}: no such file in your workspace")
    if len(p.stdout) > max_bytes:
        raise OverflowError("file too large")
    return p.stdout


def _exec(container: str, script: str, data: bytes | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", "exec", "-i", container, "sh", "-c", script],
        input=data, capture_output=True, timeout=30, check=False,
    )


def write_file(container: str, user_id: int, task_id: str, rel: str, data: bytes) -> None:
    """Create or overwrite a file in the workspace (the Files tab editor)."""
    rel = _safe_rel(rel, user_id, task_id)
    workdir = task_workdir(user_id, task_id)
    p = _exec(container, f"mkdir -p '{workdir}' && cd '{workdir}' && test ! -d '{rel}' && tar -x -C .", _tar({rel: data}))
    if p.returncode != 0:
        raise OSError(f"{rel}: could not save")


def make_dir(container: str, user_id: int, task_id: str, rel: str) -> None:
    rel = _safe_rel(rel, user_id, task_id)
    workdir = task_workdir(user_id, task_id)
    if _exec(container, f"mkdir -p '{workdir}/{rel}'").returncode != 0:
        raise OSError(f"{rel}: could not create the folder")


def remove(container: str, user_id: int, task_id: str, rel: str) -> None:
    rel = _safe_rel(rel, user_id, task_id)
    workdir = task_workdir(user_id, task_id)
    p = _exec(container, f"cd '{workdir}' && test -e '{rel}' && rm -rf -- '{rel}'")
    if p.returncode != 0:
        raise FileNotFoundError(f"{rel}: no such file in your workspace")


def find_files(container: str, user_id: int, task_id: str, ext: str, limit: int = 50) -> list[dict]:
    """Files with this extension in the workspace, newest first. Decompiler and
    apktool output (sources/, smali/, original/) is skipped: that's not the
    learner's work."""
    if not ext.isalnum() or len(ext) > 8:
        raise ValueError("bad extension")
    workdir = task_workdir(user_id, task_id)
    p = subprocess.run(
        ["docker", "exec", container, "sh", "-c",
         f"mkdir -p '{workdir}' && cd '{workdir}' && find . -maxdepth 4 -type f -name '*.{ext}' "
         "-not -path '*/sources/*' -not -path '*/resources/*' -not -path '*/smali*' -not -path '*/original/*' "
         "-not -path '*/build/*' -printf '%T@\\t%s\\t%P\\n' | sort -rn | head -" + str(int(limit))],
        capture_output=True, text=True, timeout=20, check=False,
    )
    out = []
    for line in p.stdout.splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3:
            out.append({"path": parts[2], "size": int(parts[1]), "mtime": float(parts[0])})
    return out
