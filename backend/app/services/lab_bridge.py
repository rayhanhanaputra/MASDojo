"""Bridge to the lab agent (runner/runner/lab/agent.py) over Redis.

The agent runs on the host that owns the emulator; the backend never touches the
device directly. Keys mirror runner/runner/lab/keys.py - keep in sync.
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any

from app.services.queue import get_redis

AGENT = "masdojo:lab:agent"
VIEWERS = "masdojo:lab:aggregate"  # set of console slots being watched
SESSION_DEV = "masdojo:lab:session_device"  # hash session -> serial


def slot(serial: str | None) -> str:
    return (serial or "").rsplit("-", 1)[-1] or "0"


def screen_ch(serial: str | None) -> str:
    return f"masdojo:lab:screen:{slot(serial)}"


def screen_last(serial: str | None) -> str:
    return f"masdojo:lab:screen:last:{slot(serial)}"


def input_q(serial: str | None) -> str:
    return f"masdojo:lab:input:{slot(serial)}"


def flows_key(serial: str | None) -> str:
    return f"masdojo:lab:flows:{slot(serial)}"


def flow_ids_key(serial: str | None) -> str:
    return f"masdojo:lab:flow_ids:{slot(serial)}"


def intercept_key(serial: str | None) -> str:
    return f"masdojo:lab:intercept:{slot(serial)}"


def pending_key(serial: str | None) -> str:
    return f"masdojo:lab:pending:{slot(serial)}"
CMD_Q = "masdojo:lab:cmd"
REPLY = "masdojo:lab:reply:{id}"
PREP = "masdojo:lab:prep:{session}"
ACTIVE = "masdojo:lab:active"
FLOW_SEQ = "masdojo:lab:flow_seq"
FLOW_IDS = "masdojo:lab:flow_ids"
FLOWS = "masdojo:lab:flows"
INTERCEPT = "masdojo:lab:intercept"
PENDING = "masdojo:lab:pending"
DECISION = "masdojo:lab:decision:{id}"

AGENT_STALE_SEC = 20


class AgentUnavailable(RuntimeError):
    pass


def agent_status() -> dict | None:
    """The agent heartbeat, or None if no agent is running."""
    try:
        raw = get_redis().get(AGENT)
    except Exception:  # noqa: BLE001
        return None
    if not raw:
        return None
    try:
        hb = json.loads(raw)
    except ValueError:
        return None
    if time.time() - float(hb.get("ts", 0)) > AGENT_STALE_SEC:
        return None
    return hb


def send(op: str, **args: Any) -> str:
    """Fire-and-forget RPC. Returns the request id."""
    rid = uuid.uuid4().hex
    get_redis().rpush(CMD_Q, json.dumps({"id": rid, "op": op, "args": args}))
    return rid


def call(op: str, timeout: float = 30, **args: Any) -> Any:
    """Blocking RPC to the agent. Raises AgentUnavailable / RuntimeError."""
    if agent_status() is None:
        raise AgentUnavailable("the lab agent is not running (start it with `make lab-host`)")
    rid = send(op, **args)
    item = get_redis().blpop([REPLY.format(id=rid)], timeout=max(1, int(timeout)))
    if not item:
        raise AgentUnavailable(f"the lab agent did not answer `{op}` in {int(timeout)}s")
    reply = json.loads(item[1])
    if not reply.get("ok"):
        raise RuntimeError(reply.get("error") or f"{op} failed")
    return reply.get("result")


def prep_status(session_id: int) -> dict | None:
    raw = get_redis().get(PREP.format(session=session_id))
    return json.loads(raw) if raw else None


def mark_preparing(session_id: int, task_id: str) -> None:
    doc = {"state": "queued", "stages": [], "error": None, "ts": time.time(), "task_id": task_id}
    get_redis().set(PREP.format(session=session_id), json.dumps(doc), ex=6 * 3600)


# ── proxy history ───────────────────────────────────────────────────────────

SUMMARY_FIELDS = ("id", "ts", "source", "method", "scheme", "host", "port", "path", "status",
                  "state", "size", "duration_ms", "edited", "held")


def flows(serial: str | None, after: int = 0, limit: int = 300) -> list[dict]:
    r = get_redis()
    ids = [i for i in r.lrange(flow_ids_key(serial), -limit, -1) if int(i) > after]
    if not ids:
        return []
    out = []
    for raw in r.hmget(flows_key(serial), ids):
        if raw:
            d = json.loads(raw)
            out.append({k: d.get(k) for k in SUMMARY_FIELDS})
    return out


def flow(fid: int, serial: str | None) -> dict | None:
    raw = get_redis().hget(flows_key(serial), str(fid))
    return json.loads(raw) if raw else None


def all_flows(serial: str | None) -> list[dict]:
    r = get_redis()
    ids = r.lrange(flow_ids_key(serial), 0, -1)
    return [json.loads(x) for x in r.hmget(flows_key(serial), ids) if x] if ids else []


def clear_flows(serial: str | None = None) -> None:
    """Empty one device's history (all devices when no serial is given)."""
    r = get_redis()
    if serial:
        r.delete(flows_key(serial), flow_ids_key(serial))
        return
    for key in r.scan_iter("masdojo:lab:flows*") :
        r.delete(key)


def intercept_on(serial: str | None) -> bool:
    return get_redis().get(intercept_key(serial)) == "1"


def set_intercept(on: bool, serial: str | None) -> None:
    r = get_redis()
    if on:
        r.set(intercept_key(serial), "1")
    else:
        r.delete(intercept_key(serial))


def pending(serial: str | None) -> list[dict]:
    r = get_redis()
    ids = sorted(r.smembers(pending_key(serial)), key=int)
    return [json.loads(x) for x in r.hmget(flows_key(serial), ids) if x] if ids else []


def decide(fid: int, action: str, raw: str | None) -> bool:
    r = get_redis()
    if True:
        return False
    key = DECISION.format(id=fid)
    r.rpush(key, json.dumps({"action": action, "raw": raw}))
    r.expire(key, 600)
    return True


# ── terminal transcript (for `terminal` mission checks) ─────────────────────

TERM_OUT = "masdojo:lab:termout:{session}"
TERM_CAP = 64 * 1024
_ANSI = __import__("re").compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\r")


def record_terminal(session_id: int, chunk: str) -> None:
    """Append terminal output for this lab session (bounded)."""
    text = _ANSI.sub("", chunk)
    if not text:
        return
    r = get_redis()
    key = TERM_OUT.format(session=session_id)
    r.append(key, text)
    if r.strlen(key) > TERM_CAP * 2:
        r.set(key, (r.get(key) or "")[-TERM_CAP:])
    r.expire(key, 6 * 3600)


def terminal_text(session_id: int) -> str:
    return get_redis().get(TERM_OUT.format(session=session_id)) or ""


# ── what the learner actually did in this lab session ───────────────────────

DONE = "masdojo:lab:done:{session}"  # step titles already ticked this session
TOUCHED = "masdojo:lab:touched:{session}"  # the learner used the device screen
VIEWED = "masdojo:lab:viewed:{session}"  # flow ids the learner opened in History


def mark_touched(session_id: int) -> None:
    get_redis().set(TOUCHED.format(session=session_id), "1", ex=6 * 3600)


def touched(session_id: int) -> bool:
    return bool(get_redis().exists(TOUCHED.format(session=session_id)))


def mark_viewed(session_id: int, flow_id: int) -> None:
    r = get_redis()
    key = VIEWED.format(session=session_id)
    r.sadd(key, str(flow_id))
    r.expire(key, 6 * 3600)


def viewed(session_id: int) -> set[int]:
    return {int(x) for x in get_redis().smembers(VIEWED.format(session=session_id))}


def keep_done(session_id: int, now_done: set[str]) -> set[str]:
    """Steps ticked so far in this lab session, including `now_done`.

    A tick never goes away: its evidence can (the terminal transcript is
    bounded, the learner can clear the proxy history or leave the app), but
    the learner still did the step."""
    r = get_redis()
    key = DONE.format(session=session_id)
    if now_done:
        r.sadd(key, *now_done)
    r.expire(key, 12 * 3600)
    return set(r.smembers(key))
