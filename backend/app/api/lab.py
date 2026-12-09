"""Interactive lab playground: session REST + a WebSocket terminal bridge.

The terminal spawns a PTY running `settings.lab_shell_command` and relays bytes
over the WebSocket. The default command is a shell inside the backend container
(a safe placeholder that works anywhere); on a KVM host set the command to
attach to the session device, e.g. `adb -s %(serial)s shell`, and the same
bridge gives the learner a live adb/frida shell on the emulator.
"""

from __future__ import annotations

import asyncio
import fcntl
import json
import os
import shlex
import signal
import struct
import subprocess
import termios
import time
import urllib.parse
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Response, WebSocket, status
from loguru import logger
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_or_create_solo_user
from app.core.config import settings
from app.core.security import decode_access_token
from app.core.seeds import derive_seed, generate_challenge
from app.services.curriculum import chapter_for
from app.db.session import get_db
from app.models.submission import Submission
from app.models.task import Task
from app.models.user import User
from app.schemas.lab import (
    InterceptToggle,
    LabSessionView,
    LabStartRequest,
    PendingDecision,
    RepeatRequest,
    WorkspacePath,
    WorkspaceWrite,
)
from app.services import (
    device_pool,
    docker_lab,
    instance_config,
    lab_bridge,
    lab_session,
    lab_steps,
    lab_workspace,
)
from app.services.queue import get_redis

router = APIRouter(prefix="/lab", tags=["lab"])


def _ensure_enabled(db: Session) -> None:
    if not (settings.lab_enabled and instance_config.lab_enabled(db)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "the lab playground is disabled")


def _view(sess, db: Session) -> LabSessionView:
    """Serialize a session, resolving the visual stream URL for this device."""
    stream = instance_config.get_config(db).lab_stream_url or None
    if stream and "%(serial)s" in stream:
        stream = stream % {"serial": urllib.parse.quote(sess.device_serial or "", safe="")}
    return LabSessionView(
        id=sess.id,
        task_id=sess.task_id,
        status=sess.status,
        device_serial=sess.device_serial,
        device_leased=sess.device_leased,
        expires_at=sess.expires_at,
        stream_url=stream,
    )


@router.post("/sessions", response_model=LabSessionView)
def start_session(
    body: LabStartRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> LabSessionView:
    _ensure_enabled(db)
    if db.get(Task, body.task_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    sess = lab_session.create(db, user, body.task_id)
    if body.prepare and sess.device_serial:
        _prepare(sess, db)
    view = _view(sess, db).model_dump(mode="json")
    view["device_shared"] = bool(sess.device_serial) and not sess.device_leased
    return view


def workspace_container(sess, db: Session) -> str | None:
    if instance_config.effective_solo_mode(db):
        return settings.lab_container if _lab_container_running() else None
    return docker_lab.session_container_name(sess.id)


def _prepare(sess, db: Session) -> None:
    """Kick off device preparation (agent) and fill the terminal workspace.

    Every launch starts with a clean proxy: no history from earlier labs, no
    intercept left switched on."""
    lab_bridge.clear_flows(sess.device_serial)
    lab_bridge.set_intercept(False, sess.device_serial)
    if lab_bridge.agent_status() is not None:
        lab_bridge.mark_preparing(sess.id, sess.task_id)
        lab_bridge.send(
            "prepare", session_id=sess.id, user_id=sess.user_id, task_id=sess.task_id,
            serial=sess.device_serial,
        )
    container = workspace_container(sess, db)
    if container:
        try:
            spec = generate_challenge(
                Path(settings.tasks_dir) / sess.task_id, derive_seed(sess.user_id, sess.task_id)
            )
        except Exception as exc:  # noqa: BLE001 - a broken generator must not block the lab
            logger.warning("generator failed for {}: {}", sess.task_id, exc)
            spec = None
        files = lab_workspace.collect(Path(settings.tasks_dir) / sess.task_id, spec)
        if files:
            lab_workspace.sync(container, sess.user_id, sess.task_id, files)


def _require_session(db: Session, user: User):
    _ensure_enabled(db)
    s = lab_session.get_active(db, user)
    if s is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "launch the lab first")
    return s


def _agent_call(op: str, timeout: float = 30, **args):
    try:
        return lab_bridge.call(op, timeout=timeout, **args)
    except lab_bridge.AgentUnavailable as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc


@router.get("/sessions/current/status")
def session_status(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """Launch progress + whether the device agent and the terminal are reachable."""
    s = _require_session(db, user)
    lab_session.renew_lease(s)
    agent = lab_bridge.agent_status()
    view = _view(s, db).model_dump(mode="json")
    if s.status == "waiting":
        view["queue_position"] = lab_session.queue_position(db, s.id)
        view["devices_total"] = len(lab_session._advertised_devices())
    # Sharing only happens when the pool is empty; say so rather than let the
    # learner think the wrong screen is theirs.
    view["device_shared"] = bool(s.device_serial) and not s.device_leased
    return {
        "session": view,
        "agent": agent,
        "prep": lab_bridge.prep_status(s.id),
        "terminal": bool(workspace_container(s, db)) or not instance_config.effective_solo_mode(db),
        "workdir": f"~/{s.task_id}",
    }


@router.post("/device/{action}")
def device_action(
    action: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """relaunch: restart the target app. reset: wipe its data, re-plant yours, relaunch.
    prepare: run the whole launch sequence again."""
    s = _require_session(db, user)
    if action == "prepare":
        _prepare(s, db)
        return {"queued": True}
    if action not in ("relaunch", "reset"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown device action")
    return _agent_call(action, timeout=90)


_PROBE_CACHE: dict[str, object] = {"ts": 0.0, "val": None}


def _probe(serial: str | None = None) -> dict | None:
    if time.time() - float(_PROBE_CACHE["ts"]) < 3 and _PROBE_CACHE.get("serial") == serial:
        return _PROBE_CACHE["val"]  # type: ignore[return-value]
    try:
        val = lab_bridge.call("probe", timeout=5, serial=serial)
        _PROBE_CACHE["serial"] = serial
    except Exception:  # noqa: BLE001
        val = None
    _PROBE_CACHE.update(ts=time.time(), val=val)
    return val


def _learner_answer(user_id: int, task_id: str) -> str | None:
    """This learner's seeded answer (server side only, never returned to the client)."""
    try:
        spec = generate_challenge(Path(settings.tasks_dir) / task_id, derive_seed(user_id, task_id))
    except Exception:  # noqa: BLE001
        return None
    ans = (spec or {}).get("answer")
    return str(ans) if ans else None


@router.get("/steps/{task_id}")
def mission_steps(
    task_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """The task's guided steps, with live checks against the device and proxy."""
    if db.get(Task, task_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    doc = lab_steps.load(task_id) or {"briefing": "", "steps": []}
    s = lab_session.get_active(db, user)
    since = s.created_at.timestamp() if s is not None and s.task_id == task_id else time.time() + 1
    needs_probe = any(
        isinstance(x.get("check"), dict) and x["check"].get("type") in ("foreground", "frida")
        for x in doc["steps"]
    )
    probe = _probe(s.device_serial) if (needs_probe and s is not None) else None
    passed = db.query(Submission.id).filter(
        Submission.user_id == user.id,
        Submission.task_id == task_id,
        Submission.status == "passed",
        Submission.ai_generated.is_(False),  # an AI attempt passing is not the learner solving it
    )
    solved = passed.first() is not None  # ever (the header badge)
    # The mission's last step only ticks for a pass in THIS lab session.
    solved_now = (
        s is not None
        and s.task_id == task_id
        and passed.filter(Submission.created_at >= s.created_at).first() is not None
    )
    live = s is not None and s.task_id == task_id
    steps = lab_steps.evaluate(
        doc["steps"],
        since,
        solved_now,
        probe,
        touched=live and lab_bridge.touched(s.id),
        viewed=lab_bridge.viewed(s.id) if live else set(),
        terminal=(lambda: lab_bridge.terminal_text(s.id)) if live else None,
        answer=lambda: _learner_answer(user.id, task_id),
        serial=s.device_serial if live else None,
    )
    if live:
        # Progress only moves forward within a lab session.
        kept = lab_bridge.keep_done(s.id, {x["title"] for x in steps if x["auto"] and x["done"]})
        for x in steps:
            # A pass in this session means the lab is done, however they got there.
            x["done"] = x["done"] or solved_now or (x["auto"] and x["title"] in kept)
    return {
        "chapter": chapter_for(task_id),
        "briefing": doc["briefing"],
        "steps": steps,
        "solved": solved,
    }


@router.get("/review/{task_id}")
def session_review(
    task_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """What the learner ran in this lab session, what failed and why, and
    feedback on their technique."""
    from sqlalchemy import select

    from app.models.progress import Progress
    from app.services import lab_review

    s = lab_session.get_active(db, user)
    if s is None or s.task_id != task_id:
        return lab_review.review("", [])
    steps = mission_steps(task_id, db, user)["steps"]
    progress = db.scalar(select(Progress).where(Progress.user_id == user.id, Progress.task_id == task_id))
    return lab_review.review(lab_bridge.terminal_text(s.id), steps, min(progress.max_hint_tier, 3) if progress else 0)


# ── workspace files (the Files tab) ─────────────────────────────────────────

_VIEW_MAX = 5 * 1024 * 1024


def _workspace_or_409(db: Session, user: User):
    s = _require_session(db, user)
    container = workspace_container(s, db)
    if not container:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "the lab workstation is not running")
    return s, container


@router.get("/workspace")
def workspace_list(
    path: str = Query(default=""),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    s, container = _workspace_or_409(db, user)
    try:
        entries = lab_workspace.list_dir(container, s.user_id, s.task_id, path)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    return {"path": path.strip("/"), "entries": entries}


@router.get("/workspace/find")
def workspace_find(
    ext: str = Query(..., max_length=8),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """The learner's own files of one type (e.g. their .js hooks), newest first."""
    s, container = _workspace_or_409(db, user)
    try:
        return {"files": lab_workspace.find_files(container, s.user_id, s.task_id, ext)}
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc


@router.get("/workspace/file")
def workspace_file(
    path: str = Query(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    s, container = _workspace_or_409(db, user)
    try:
        data = lab_workspace.read_file(container, s.user_id, s.task_id, path, _VIEW_MAX)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "file is larger than 5 MB") from exc
    # Reading a file in the Files tab is evidence like `cat` in the terminal.
    if len(data) <= 64 * 1024 and b"\0" not in data[:4096]:
        lab_bridge.record_terminal(s.id, f"\n~ $ open {path}\n{data.decode('utf-8', 'replace')}\n")
    name = path.rsplit("/", 1)[-1].replace('"', "")
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


def _workspace_op(fn, db: Session, user: User, *args) -> dict:
    s, container = _workspace_or_409(db, user)
    try:
        fn(container, s.user_id, s.task_id, *args)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return {"ok": True}


@router.put("/workspace/file")
def workspace_save(body: WorkspaceWrite, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    """Save a text file from the Files tab editor."""
    return _workspace_op(lab_workspace.write_file, db, user, body.path, body.content.encode())


@router.post("/workspace/dir")
def workspace_mkdir(body: WorkspacePath, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    return _workspace_op(lab_workspace.make_dir, db, user, body.path)


@router.delete("/workspace/file")
def workspace_delete(path: str = Query(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    return _workspace_op(lab_workspace.remove, db, user, path)


# ── proxy (the "Burp" tab) ──────────────────────────────────────────────────


@router.get("/proxy/flows")
def proxy_flows(
    after: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    s = _require_session(db, user)
    return {"flows": lab_bridge.flows(s.device_serial, after),
            "intercept": lab_bridge.intercept_on(s.device_serial),
            "pending": len(lab_bridge.pending(s.device_serial))}


@router.get("/proxy/flows/{flow_id}")
def proxy_flow(
    flow_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    sess = _require_session(db, user)
    f = lab_bridge.flow(flow_id, sess.device_serial)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "flow not found")
    lab_bridge.mark_viewed(sess.id, flow_id)
    return f


@router.delete("/proxy/flows", status_code=status.HTTP_204_NO_CONTENT)
def proxy_clear(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> None:
    s = _require_session(db, user)
    lab_bridge.clear_flows(s.device_serial)


@router.get("/proxy/intercept")
def proxy_intercept(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    s = _require_session(db, user)
    return {"on": lab_bridge.intercept_on(s.device_serial),
            "pending": lab_bridge.pending(s.device_serial)}


@router.put("/proxy/intercept")
def proxy_set_intercept(
    body: InterceptToggle,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    s = _require_session(db, user)
    lab_bridge.set_intercept(body.on, s.device_serial)
    return {"on": body.on}


@router.post("/proxy/pending/{flow_id}")
def proxy_decide(
    flow_id: int,
    body: PendingDecision,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    _require_session(db, user)
    if body.action not in ("forward", "drop"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "action must be forward or drop")
    if body.raw is not None and len(body.raw) > 512 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "request too large")
    if not lab_bridge.decide(flow_id, body.action, body.raw):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "that request is no longer held")
    return {"ok": True}


@router.post("/proxy/repeat")
def proxy_repeat(
    body: RepeatRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    _require_session(db, user)
    if len(body.raw) > 512 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "request too large")
    return _agent_call(
        "repeat", timeout=30, raw=body.raw, scheme=body.scheme, host=body.host, port=body.port
    )


@router.get("/sessions/current", response_model=LabSessionView)
def current_session(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> LabSessionView:
    _ensure_enabled(db)
    s = lab_session.get_active(db, user)
    if s is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no active lab session")
    return _view(s, db)


@router.post("/sessions/current/extend", response_model=LabSessionView)
def extend_session(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> LabSessionView:
    """More time on the live lab, without losing its progress, history or terminal."""
    _ensure_enabled(db)
    s = lab_session.extend(db, user)
    if s is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "the lab session has ended")
    return _view(s, db)


@router.delete("/sessions/current", status_code=status.HTTP_204_NO_CONTENT)
def end_session(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    _ensure_enabled(db)
    held = lab_session.get_active(db, user)
    freed = held.device_serial if held else None
    if lab_session.end(db, user) and lab_bridge.agent_status() is not None:
        lab_bridge.send("release")
        _hand_over(db, freed)


def _on_claimed_sessions(sess) -> None:  # noqa: ANN001
    """Prepare a session that just received a freed phone (from expiry).

    The passing DB session is closed by then, so reopen one for the prep."""
    from app.db.session import SessionLocal as _Session

    with _Session() as db:
        _prepare(sess, db)


lab_session.register_claim_hook(_on_claimed_sessions)


def _hand_over(db: Session, serial: str | None) -> None:
    """Pass a freed phone to whoever is first in line, and prepare it for them."""
    if not serial:
        return
    nxt = lab_session.claim_next(db, serial)
    if nxt is not None:
        _prepare(nxt, db)


# ── WebSocket terminal bridge ───────────────────────────────────────────────


def _resolve_ws_user(token: str | None, db: Session) -> User | None:
    """Authenticate a WebSocket caller. Browsers can't set Authorization on a
    WebSocket, so the access token is passed as a query param (solo mode needs
    none). Returns None if the caller can't be resolved."""
    # A real token wins even in solo, so rehearsal accounts see their own session.
    if instance_config.effective_solo_mode(db) and not token:
        return get_or_create_solo_user(db)
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        return None
    try:
        user = db.get(User, int(payload["sub"]))
    except (TypeError, ValueError):
        return None
    return user if user and user.is_active else None


_HOST_GATEWAY = "host.docker.internal"


def _host_agent_device(sess) -> str | None:
    """The serial the device agent is attached to, when it is this session's
    device and it is online. None keeps the container isolated for static work."""
    hb = lab_bridge.agent_status() or {}
    serial = hb.get("serial")
    if not serial or not hb.get("device_online"):
        return None
    if sess.device_serial and sess.device_serial != serial:
        return None
    return serial if lab_session.valid_serial(serial) else None


def _lab_container_running() -> bool:
    """True if the isolated lab container is up and reachable via docker."""
    if not settings.lab_container:
        return False
    try:
        out = subprocess.run(
            ["docker", "inspect", "-f", "{{.State.Running}}", settings.lab_container],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return out.returncode == 0 and out.stdout.strip() == "true"


def _inner_command(serial: str | None) -> str:
    inner = settings.lab_shell_command
    if "%(serial)s" in inner:
        # Shell-quote the serial: it originates from the runner heartbeat / DB,
        # not a trusted literal, so it must not inject shell syntax into the adb
        # command (e.g. `adb -s %(serial)s shell`).
        inner = inner % {"serial": shlex.quote(serial or "")}
    return inner


def _resolve_command(sess, solo: bool, db: Session) -> tuple[list[str] | None, str | None]:
    """Build the terminal command and an optional notice to show the learner.

    Hosted: exec into this session's OWN hardened, ephemeral container. If an
    admin enabled device access AND the device pool allocates one, the container
    joins that device's DEDICATED network (never the host bridge); otherwise it
    stays network-isolated (static analysis) and we note why. Solo: the shared
    workstation (or a local placeholder) is fine for a single operator. argv is
    None when no safe shell is available (never the secret-bearing backend)."""
    if not solo:
        network, adb_socket, serial, notice = "none", None, None, None
        if instance_config.lab_allow_device_hosted(db):
            binding = device_pool.allocate(sess.id, sess.user_id, db)
            if binding is not None:
                network, adb_socket, serial = binding.network, binding.adb_socket, binding.serial
            elif _host_agent_device(sess):
                # No emulator container pool (a Mac has no /dev/kvm). The device
                # agent runs next to a real emulator on the host, so reuse it:
                # the session container joins the host gateway and points adb at
                # the operator's adb server. Reachable, still not the host
                # bridge, and only when the agent reports the device online.
                serial = _host_agent_device(sess)
                # Plain bridge (not "none"): the container needs a route to the
                # host gateway for adb. Host services stay unpublished, so all it
                # reaches is the operator's adb server.
                network = "bridge"
                port = instance_config.get_config(db).lab_emulator_adb_port
                adb_socket = f"tcp:{_HOST_GATEWAY}:{port}"
                # The shell is self-explanatory; only speak up when something is
                # actually missing (handled below).
                notice = None
            else:
                notice = (
                    "Device access is on but no device is available, so this shell "
                    "has static-analysis tools only."
                )
        cfg = instance_config.get_config(db)
        name = docker_lab.ensure_session_container(
            sess.id,
            network=network,
            adb_socket=adb_socket,
            extra_hosts=(network == "bridge"),
            mem=cfg.lab_mem_limit,
            cpus=cfg.lab_cpu_limit,
            pids=cfg.lab_pids_limit,
        )
        if not name:
            return None, None
        # Same shell as solo: the learner's own task workspace as HOME, the lab
        # rcfile for the prompt. Only where it lives differs (their own tmpfs).
        workdir = lab_workspace.task_workdir(sess.user_id, sess.task_id)
        w = shlex.quote(workdir)
        bootstrap = (
            f"mkdir -p {w} && cd {w} && export HOME={w} && exec {_inner_command(serial)}"
        )
        env = ["-e", f"TASK={sess.task_id}"]
        if serial:
            env += ["-e", f"ANDROID_SERIAL={serial}"]
        # `-i -t` together: `-t` gives the inner process the terminal the backend
        # already holds on a PTY, so bash gets job control instead of warning
        # "cannot set terminal process group".
        return ["docker", "exec", "-it", *env, name, "bash", "-lc", bootstrap], notice

    # Solo: single trusted operator on their own machine.
    agent = lab_bridge.agent_status() or {}
    serial = agent.get("serial") or sess.device_serial
    inner = _inner_command(serial)
    if _lab_container_running():
        workdir = lab_workspace.task_workdir(sess.user_id, sess.task_id)
        # A clean shell: HOME is the task workspace, no banner, nothing spilled.
        w = shlex.quote(workdir)
        bootstrap = f"mkdir -p {w} && cd {w} && export HOME={w} && exec {_inner_command(serial)}"
        env = ["-e", f"TASK={sess.task_id}"]
        if serial and lab_session.valid_serial(serial):
            env += ["-e", f"ANDROID_SERIAL={serial}"]
        return ["docker", "exec", "-it", *env, settings.lab_container, "bash", "-lc", bootstrap], None
    return shlex.split(inner), None


@router.websocket("/terminal")
async def terminal(
    ws: WebSocket,
    session_id: int = Query(...),
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> None:
    if not (settings.lab_enabled and instance_config.lab_enabled(db)):
        await ws.close(code=1008)
        return
    user = _resolve_ws_user(token, db)
    if user is None:
        await ws.close(code=1008)
        return
    sess = lab_session.get_for_terminal(db, session_id, user)
    if sess is None:
        await ws.close(code=1008)
        return

    solo = instance_config.effective_solo_mode(db)
    argv, notice = _resolve_command(sess, solo, db)
    if argv is None:
        await ws.accept()
        await ws.send_text(
            "\r\nNo lab workstation is running. Start it with "
            "`docker compose --profile lab up -d lab`.\r\n"
        )
        await ws.close(code=1011)
        return

    await ws.accept()
    if notice:
        await ws.send_text(f"\r\n{notice}\r\n")
    logger.info(
        "lab terminal opened: session={} user={} device={}",
        sess.id,
        user.id,
        sess.device_serial or "placeholder",
    )

    # Spawn the command on a PTY so interactive tools (frida, adb shell) behave.
    master_fd, slave_fd = os.openpty()
    # Sensible default window size; the client can resize via a control message.
    _set_winsize(master_fd, 40, 120)
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            stdin=slave_fd,
            stdout=slave_fd,
            stderr=slave_fd,
            start_new_session=True,
        )
    except FileNotFoundError:
        await ws.send_text(f"\r\nCommand not found: {argv[0]}\r\n")
        await ws.close(code=1011)
        os.close(master_fd)
        os.close(slave_fd)
        return
    os.close(slave_fd)

    loop = asyncio.get_running_loop()

    async def pty_to_ws() -> None:
        try:
            while True:
                data = await loop.run_in_executor(None, _safe_read, master_fd)
                if not data:
                    break
                text = data.decode(errors="replace")
                await ws.send_text(text)
                try:
                    lab_bridge.record_terminal(sess.id, text)
                except Exception:  # noqa: BLE001 - checks are best-effort
                    pass
        except Exception:  # noqa: BLE001 - client gone / fd closed
            pass

    reader = asyncio.create_task(pty_to_ws())
    try:
        while True:
            msg = await ws.receive_text()
            if msg.startswith("\x00resize:"):
                _handle_resize(master_fd, msg)
                continue
            os.write(master_fd, msg.encode())
    except Exception:  # noqa: BLE001 - normal disconnect
        pass
    finally:
        reader.cancel()
        try:
            proc.send_signal(signal.SIGHUP)
        except ProcessLookupError:
            pass
        os.close(master_fd)
        logger.info("lab terminal for session {} closed", sess.id)


def _safe_read(fd: int) -> bytes:
    try:
        return os.read(fd, 4096)
    except OSError:
        return b""


def _set_winsize(fd: int, rows: int, cols: int) -> None:
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))


def _handle_resize(fd: int, msg: str) -> None:
    # Control message format: "\x00resize:<cols>,<rows>"
    try:
        cols, rows = (int(x) for x in msg[len("\x00resize:") :].split(","))
        _set_winsize(fd, rows, cols)
    except (ValueError, OSError):
        pass


# ── Live device screen (WebSocket) ──────────────────────────────────────────

_INPUT_TYPES = {"down", "move", "up", "key", "text"}


@router.websocket("/screen")
async def screen(
    ws: WebSocket,
    session_id: int = Query(...),
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> None:
    """Relay the device screen (JPEG frames, binary) and the learner's input.

    Frames are published per device by the lab agent; this endpoint keeps that
    device in the WATCHED set while the socket is open, so only phones someone
    is looking at are streamed, and each viewer sees only their own.
    Client -> server messages are JSON input events:
      {"t":"down"|"move"|"up","x":0..1,"y":0..1} {"t":"key","key":"back"} {"t":"text","text":"..."}
    """
    import redis.asyncio as aioredis

    if not (settings.lab_enabled and instance_config.lab_enabled(db)):
        await ws.close(code=1008)
        return
    user = _resolve_ws_user(token, db)
    sess = lab_session.get_for_terminal(db, session_id, user) if user else None
    if sess is None:
        await ws.close(code=1008)
        return
    await ws.accept()

    r = aioredis.from_url(settings.redis_url)
    pubsub = r.pubsub()
    slot = lab_bridge.slot(sess.device_serial)
    await pubsub.subscribe(lab_bridge.screen_ch(sess.device_serial))
    latest: dict[str, bytes | None] = {"frame": await r.get(lab_bridge.screen_last(sess.device_serial))}
    have = asyncio.Event()
    if latest["frame"]:
        have.set()

    async def keep_watching() -> None:
        while True:
            await r.sadd(lab_bridge.VIEWERS, slot)
            await r.expire(lab_bridge.VIEWERS, 6)
            agent = lab_bridge.agent_status()
            await ws.send_text(json.dumps({"type": "agent", "agent": agent}))
            await asyncio.sleep(2)

    async def read_frames() -> None:
        async for msg in pubsub.listen():
            if msg.get("type") == "message":
                latest["frame"] = msg["data"]
                have.set()

    async def send_frames() -> None:
        while True:
            await have.wait()
            have.clear()
            frame = latest["frame"]
            if frame:
                await ws.send_bytes(frame)

    async def read_input() -> None:
        sync_r = get_redis()
        touched_marked = False
        while True:
            raw = await ws.receive_text()
            try:
                ev = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(ev, dict) or ev.get("t") not in _INPUT_TYPES:
                continue
            clean = {"t": ev["t"]}
            if ev["t"] in ("down", "move", "up"):
                try:
                    clean["x"], clean["y"] = float(ev.get("x")), float(ev.get("y"))
                except (TypeError, ValueError):
                    continue
            elif ev["t"] == "key":
                clean["key"] = str(ev.get("key", ""))[:20]
            else:
                clean["text"] = str(ev.get("text", ""))[:500]
            sync_r.rpush(lab_bridge.input_q(sess.device_serial), json.dumps(clean))
            if not touched_marked:
                lab_bridge.mark_touched(sess.id)
                touched_marked = True
            sync_r.ltrim(lab_bridge.input_q(sess.device_serial), -200, -1)

    tasks = [asyncio.create_task(c()) for c in (keep_watching, read_frames, send_frames, read_input)]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for t in tasks:
            t.cancel()
        try:
            await pubsub.unsubscribe()
            await r.aclose()
        except Exception:  # noqa: BLE001
            pass
