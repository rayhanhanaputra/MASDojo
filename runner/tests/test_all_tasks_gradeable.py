"""Every implemented task must detect a correct submission (PASS) and reject a
wrong one (FAIL) in dry-run — the payload-detection system, exercised end to end
across the whole curriculum. Also verifies the crypto tasks' committed
ciphertext genuinely decrypts to the expected flag (so they're really solvable).
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest
import yaml
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from runner.grade_runner import GradeRunner
from runner.seeds import generate_challenge

# A fixed seed for grading seeded tasks in the harness.
_TEST_SEED = "test-seed-0123456789"

REPO = Path(__file__).resolve().parents[2]
TASKS = REPO / "tasks"
# 005 (network_assert) needs a live capture; covered separately in
# test_reference_graders.py with a faithful NetworkCapture fake. 009 now grades
# in dry-run too (static fallback of the behavioral Frida grader).
# 012 (patch_assert) is graded by running the learner's uploaded APK, which can
# only be verified on a device, not in dry-run.
LIVE_ONLY = {"005-intercept-api-call", "012-patch-rebuild-resign"}


def _implemented():
    out = []
    for y in sorted(TASKS.glob("*/task.yaml")):
        if y.parent.name.startswith("_") or y.parent.name in LIVE_ONLY:
            continue
        meta = yaml.safe_load(y.read_text())
        if meta.get("grader_status") == "implemented":
            out.append((y.parent, meta))
    return out


def _correct_submission(pkg: Path, meta: dict) -> dict:
    # Seeded tasks have no static expected.json — regenerate the seed's answer.
    seeded = generate_challenge(pkg, _TEST_SEED)
    if seeded is not None:
        return {"value": seeded["answer"]}
    expected = json.loads((pkg / "grader" / "expected.json").read_text())
    if "frida" in expected:
        spec = expected["frida"]
        ret = spec.get("returns", "true")
        script = (
            "Java.perform(function(){"
            f'var C=Java.use("{spec.get("class","X")}");'
            f'C.{spec.get("method","m")}.implementation=function(){{ send("x"); return {ret}; }};'
            "});"
        )
        for needle in spec.get("must_contain", []):
            if needle not in script:
                script += f"/*{needle}*/"
        return {"script": script}
    value = expected.get("value") or expected.get("flag") or expected.get("secret")
    return {"value": value}


def test_every_implemented_task_grades_correct_and_wrong():
    tasks = _implemented()
    assert len(tasks) >= 22, f"expected the full curriculum implemented, got {len(tasks)}"
    runner = GradeRunner(emulator=None)
    for pkg, meta in tasks:
        ok = runner.grade(pkg, _correct_submission(pkg, meta), seed=_TEST_SEED)
        assert ok.passed, f"{pkg.name}: correct submission did not PASS ({ok.evidence})"

        wrong = {"script": "Java.perform(function(){});"} if meta["success_type"] == "frida_assert" \
            else {"value": "definitely-not-the-answer"}
        bad = runner.grade(pkg, wrong, seed=_TEST_SEED)
        assert not bad.passed, f"{pkg.name}: a wrong submission incorrectly PASSED"


def _solve_from_served_files(tid: str, files: dict) -> str:
    """Solve the learner's OWN generated challenge the way they would — from the
    workspace files plus what the lab planted on the device (no access to the answer)."""
    import re

    if tid.startswith("031"):  # AES-CBC, IV prefixed; key = hex part of the API key
        hx = re.search(r"msd_live_sk_([0-9a-f]{32})", files["decompiled/BuildConfig.java"]).group(1)
        blob = base64.b64decode(files["secret.enc"])
        dec = Cipher(algorithms.AES(bytes.fromhex(hx)), modes.CBC(blob[:16])).decryptor()
        ct = blob[16:]
    else:  # 032 — AES-ECB, XOR-obfuscated baked-in key
        java = files["decompiled/CryptoUtil.java"]
        mask = int(re.search(r"K_XOR = 0x([0-9a-f]+)", java).group(1), 16)
        k_enc = bytes.fromhex(re.search(r'K_ENC = "([0-9a-f]+)"', java).group(1))
        dec = Cipher(algorithms.AES(bytes(b ^ mask for b in k_enc)), modes.ECB()).decryptor()
        ct = base64.b64decode(files["weak.enc"])
    pt = dec.update(ct) + dec.finalize()
    return pt[: -pt[-1]].decode()


@pytest.mark.parametrize("tid", ["031-decrypt-recovered-key", "032-break-weak-crypto"])
@pytest.mark.parametrize("seed", ["learner-a", "learner-b"])
def test_crypto_tasks_are_actually_solvable(tid, seed):
    spec = generate_challenge(TASKS / tid, seed)
    device = {
        f["path"].rsplit("/", 1)[-1]: f["content"] for f in (spec.get("device") or {}).get("files", [])
    }
    assert spec["answer"] not in json.dumps(spec["files"]), f"{tid}: answer leaked in a file"
    assert spec["answer"] not in json.dumps(device), f"{tid}: answer planted in the clear"
    assert _solve_from_served_files(tid, {**spec["files"], **device}) == spec["answer"], (
        f"{tid}: the learner's ciphertext does not decrypt to their flag"
    )
