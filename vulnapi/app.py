"""VaultBank API — an intentionally-vulnerable REST backend for Lab 3.

This is the *live* target for the API-abuse module: learners exploit it directly
(curl / Burp / mitmproxy) to recover the flags, then submit them to MASDojo,
which grades by value. It holds no real data.

Per-learner seeding: every learner gets a lab handle (`agent-<10 hex>`) in their
task brief and logs in with it. All data and flags are derived from that handle
and this install's INSTALL_SALT, so each learner's flags are different and can't
be computed from the public source (the salt never leaves the operator's .env).
`flag_for()` must stay identical to the copies in each task's
challenge/generate.py — tests enforce it.

Vulnerabilities:
  - IDOR (MASVS-AUTH, task 27): GET /orders/{id} authenticates the caller but
    never checks they own the order, so walking the ids next to your own reads
    another customer's order, which carries the flag.
  - Broken auth / JWT alg:none (MASVS-AUTH, task 28): the token verifier trusts
    the header `alg`. A forged, unsigned `{"alg":"none"}` token with role=admin
    is accepted, unlocking /admin/ledger (and the capstone /admin/vault, 101).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
from typing import Any

from fastapi import FastAPI, Form, Header, HTTPException
from pydantic import BaseModel

# The HS256 signing secret (a real server would keep this out of reach; here the
# point is that the alg:none path skips signature checks entirely).
_SECRET = b"vaultbank-jwt-signing-secret"

# Same per-install salt the MASDojo backend/runner use to seed learners.
INSTALL_SALT = os.environ.get("INSTALL_SALT", "")

HANDLE_RE = re.compile(r"^agent-[0-9a-f]{10}$")

_FLAG_PREFIX = {"071": "id0r_cr0ss_us3r", "072": "jwt_n0n3_f0rg3d", "101": "full_ch41n_pwn3d"}


def flag_for(task: str, handle: str, salt: str | None = None) -> str:
    """The flag `task` releases to `handle` on this install."""
    key = (INSTALL_SALT if salt is None else salt).encode()
    mac = hmac.new(key, f"vulnapi|{task}|{handle}".encode(), hashlib.sha256).hexdigest()
    return f"FLAG{{{_FLAG_PREFIX[task]}_{mac[:16]}}}"


def orders_for(handle: str) -> dict[int, dict[str, Any]]:
    """The handle's order namespace: two mundane orders of its own, and a nearby
    one belonging to someone else that holds the 071 flag."""
    h = hashlib.sha256(f"orders|{handle}".encode()).hexdigest()
    base = 1000 + int(h[:4], 16) % 8000
    # The victim sits a couple of ids above yours, so walking upward finds it fast.
    victim = base + 2 + int(h[4:6], 16) % 4
    return {
        base: {"id": base, "owner": handle, "item": "Rent, March", "total": "1450.00", "note": "monthly standing order"},
        base + 1: {"id": base + 1, "owner": handle, "item": "Electricity bill", "total": "86.20", "note": "paid on time"},
        victim: {
            "id": victim,
            "owner": "ceo",
            "item": "Wire transfer",
            "total": "250000.00",
            "note": flag_for("071", handle),
        },
    }


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64u(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def make_jwt(payload: dict[str, Any]) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    h = _b64u(json.dumps(header).encode())
    p = _b64u(json.dumps(payload).encode())
    sig = _b64u(hmac.new(_SECRET, f"{h}.{p}".encode(), hashlib.sha256).digest())
    return f"{h}.{p}.{sig}"


def decode_jwt(token: str) -> dict[str, Any]:
    """VULNERABILITY (task 28): trusts the header `alg`. When it is `none` the
    payload is accepted with no signature — the classic alg-confusion forge."""
    try:
        h_b64, p_b64, sig_b64 = token.split(".")
        header = json.loads(_unb64u(h_b64))
        payload = json.loads(_unb64u(p_b64))
    except Exception:
        raise HTTPException(401, "malformed token")

    if str(header.get("alg", "")).lower() == "none":
        return payload  # <-- no signature required

    expected = _b64u(hmac.new(_SECRET, f"{h_b64}.{p_b64}".encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(expected, sig_b64):
        raise HTTPException(401, "bad signature")
    return payload


def _claims(authorization: str | None) -> dict[str, Any]:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "missing bearer token")
    return decode_jwt(authorization.split(" ", 1)[1])


app = FastAPI(title="VaultBank API (intentionally vulnerable)")


class Login(BaseModel):
    username: str
    password: str = ""


def pulse_token(code: str, salt: str | None = None) -> str:
    """Pulse device token (task 26), issued per enrollment code. Must match
    tasks/26-intercept-api-call/backend/server.py and its generator."""
    key = (INSTALL_SALT if salt is None else salt).encode()
    mac = hmac.new(key, f"pulse|{code}".encode(), hashlib.sha256).hexdigest()
    return f"FLAG{{n3tw0rk_1nt3rc3pt3d_{mac[:16]}}}"


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def _handle(claims: dict[str, Any]) -> str:
    sub = str(claims.get("sub", ""))
    if not HANDLE_RE.match(sub):
        raise HTTPException(403, "unknown principal: use the lab handle from your task brief")
    return sub


@app.post("/login")
def login(body: Login) -> dict[str, str]:
    # Your lab handle (from the task brief) mints a normal-user token
    # (role=user). Escalating to admin is the learner's job (task 28).
    if not HANDLE_RE.match(body.username):
        raise HTTPException(401, "log in with the lab handle from your task brief (agent-xxxxxxxxxx)")
    token = make_jwt({"sub": body.username, "role": "user"})
    return {"access_token": token, "token_type": "bearer"}


@app.get("/orders")
def list_orders(authorization: str | None = Header(None)) -> list[dict[str, Any]]:
    """The caller's own payment orders. Correctly scoped: this is how the app
    learns which ids are yours. The flaw is in the detail route below."""
    handle = _handle(_claims(authorization))
    return [
        {"id": o["id"], "item": o["item"], "total": o["total"]}
        for o in orders_for(handle).values()
        if o["owner"] == handle
    ]


@app.get("/orders/{order_id}")
def get_order(order_id: int, authorization: str | None = Header(None)) -> dict[str, Any]:
    handle = _handle(_claims(authorization))  # authenticated…
    order = orders_for(handle).get(order_id)
    if not order:
        raise HTTPException(404, "no such order")
    # VULNERABILITY (IDOR, task 27): no check that the caller owns this order.
    return order


@app.get("/admin/ledger")
def admin_ledger(authorization: str | None = Header(None)) -> dict[str, Any]:
    claims = _claims(authorization)
    if claims.get("role") != "admin":
        raise HTTPException(403, "admin role required")
    # Reached only by forging an alg:none token with role=admin (task 28).
    return {"ledger": "internal", "flag": flag_for("072", _handle(claims))}


@app.get("/admin/vault")
def admin_vault(authorization: str | None = Header(None)) -> dict[str, Any]:
    # Capstone (task 30): the final flag is only released to an admin caller, so
    # the learner must chain the earlier techniques (culminating in the alg:none
    # admin-token forge from task 28) to reach it. It exists in no file.
    claims = _claims(authorization)
    if claims.get("role") != "admin":
        raise HTTPException(403, "admin role required")
    return {"vault": "master", "flag": flag_for("101", _handle(claims))}


# ── Pulse API (task 26) ───────────────────────────────────────────────────────
# The Pulse app enrolls with the code from the learner's brief and is issued a
# device token, then leaks it in a cleartext telemetry heartbeat. Published on
# host port 8090 as well (docker-compose), which is where the app points.


@app.post("/api/v1/enroll")
def pulse_enroll(code: str = Form("")) -> dict[str, str]:
    if not code.strip():
        raise HTTPException(400, "missing enrollment code")
    return {"device_token": pulse_token(code.strip())}


@app.post("/api/v1/telemetry")
def pulse_telemetry() -> dict[str, str]:
    return {"status": "accepted"}
