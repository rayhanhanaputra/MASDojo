"""The vulnerable API must be genuinely exploitable per learner, and the flags it
releases must equal what each task's seeded generator expects (27 IDOR, 28 JWT
alg:none, 101 capstone) — the vulnapi <-> grader parity contract."""

from __future__ import annotations

import base64
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ["INSTALL_SALT"] = "test-install-salt"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app as vulnapi  # noqa: E402

vulnapi.INSTALL_SALT = os.environ["INSTALL_SALT"]
client = TestClient(vulnapi.app)
TASKS = ROOT.parent / "tasks"


def _gen(task_id: str, seed: str) -> dict:
    spec = importlib.util.spec_from_file_location(task_id, TASKS / task_id / "challenge" / "generate.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.generate(seed), mod


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _forge_alg_none(payload: dict) -> str:
    header = _b64u(json.dumps({"alg": "none", "typ": "JWT"}).encode())
    body = _b64u(json.dumps(payload).encode())
    return f"{header}.{body}."  # empty signature


def _login(handle: str) -> dict:
    tok = client.post("/login", json={"username": handle, "password": "x"}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_idor_reads_another_users_order_with_this_learners_flag():
    spec, mod = _gen("27-idor-backend", "learner-A")
    handle = mod._handle("learner-A")
    hdr = _login(handle)
    own = mod._own_order(handle)
    assert "FLAG" not in client.get(f"/orders/{own}", headers=hdr).text  # mundane
    found = None
    for oid in range(own - 5, own + 45):  # the learner's enumeration
        r = client.get(f"/orders/{oid}", headers=hdr)
        if r.status_code == 200 and r.json()["owner"] != handle:
            found = r.json()["note"]
    assert found == spec["answer"]


def test_flags_differ_per_learner_and_per_install():
    a, mod = _gen("28-broken-auth-token-forgery", "learner-A")
    b, _ = _gen("28-broken-auth-token-forgery", "learner-B")
    assert a["answer"] != b["answer"]
    h = mod._handle("learner-A")
    assert vulnapi.flag_for("072", h) != vulnapi.flag_for("072", h, salt="another-install")


@pytest.mark.parametrize(
    "task_id,path", [("28-broken-auth-token-forgery", "/admin/ledger"), ("30-full-chain", "/admin/vault")]
)
def test_admin_requires_forged_alg_none_token_as_yourself(task_id, path):
    spec, mod = _gen(task_id, "learner-A")
    handle = mod._handle("learner-A")
    assert client.get(path, headers=_login(handle)).status_code == 403  # normal user
    forged = {"Authorization": f"Bearer {_forge_alg_none({'sub': handle, 'role': 'admin'})}"}
    resp = client.get(path, headers=forged)
    assert resp.status_code == 200 and resp.json()["flag"] == spec["answer"]
    # A forged admin token for a made-up principal gets nothing.
    bogus = {"Authorization": f"Bearer {_forge_alg_none({'sub': 'u1001', 'role': 'admin'})}"}
    assert client.get(path, headers=bogus).status_code == 403


def test_jwt_in_the_brief_is_a_real_token_for_the_learner():
    spec, mod = _gen("28-broken-auth-token-forgery", "learner-A")
    tok = next(ln for ln in spec["files"]["jwt.txt"].splitlines() if ln.startswith("eyJ"))
    hdr = {"Authorization": f"Bearer {tok}"}
    assert client.get("/admin/ledger", headers=hdr).status_code == 403  # valid, but role=user


def test_login_requires_a_lab_handle_and_auth_is_enforced():
    assert client.post("/login", json={"username": "demo", "password": "demo"}).status_code == 401
    assert client.get("/orders/1337").status_code == 401
    assert client.get("/admin/ledger").status_code == 401
    assert client.get("/admin/vault").status_code == 401
    bad = {"Authorization": "Bearer a.b.c"}
    assert client.get("/admin/vault", headers=bad).status_code == 401


def test_pulse_enrollment_token_parity_across_server_vulnapi_and_grader():
    """005: the token the app is issued (by vulnapi, or the runner's bundled mock
    backend) must equal what the grader expects for that learner."""
    spec, _ = _gen("26-intercept-api-call", "learner-A")
    code = spec["launch_extras"]["enroll"]
    r = client.post("/api/v1/enroll", data={"code": code})
    assert r.status_code == 200 and r.json()["device_token"] == spec["answer"]
    assert client.post("/api/v1/enroll", data={"code": ""}).status_code == 400

    srv_spec = importlib.util.spec_from_file_location(
        "pulse_server", TASKS / "26-intercept-api-call" / "backend" / "server.py"
    )
    srv = importlib.util.module_from_spec(srv_spec)
    srv_spec.loader.exec_module(srv)
    assert srv.pulse_token(code) == spec["answer"]
    other, _ = _gen("26-intercept-api-call", "learner-B")
    assert other["answer"] != spec["answer"]
    assert spec["answer"] not in json.dumps(spec["files"])


def test_order_list_is_scoped_to_the_caller_and_points_at_the_idor():
    handle = "agent-0123456789"
    tok = client.post("/login", json={"username": handle, "password": "x"}).json()["access_token"]
    hdr = {"Authorization": f"Bearer {tok}"}
    mine = client.get("/orders", headers=hdr).json()
    # Only the caller's own orders are listed; the victim's never is.
    assert len(mine) == 2 and all("note" not in o for o in mine)
    assert {o["id"] for o in mine} == {i for i, o in vulnapi.orders_for(handle).items() if o["owner"] == handle}
    # The detail route is the vulnerable one: the victim's id is readable.
    victim = next(i for i, o in vulnapi.orders_for(handle).items() if o["owner"] != handle)
    assert client.get(f"/orders/{victim}", headers=hdr).json()["owner"] == "ceo"
    assert client.get("/orders").status_code == 401
