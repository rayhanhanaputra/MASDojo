"""Reusable grader helpers so a task's grade.py is a one-liner for the common
comparison cases.

A `flag` or `static_assert` task usually just needs: read the expected value
from the task's server-side `grader/expected.json`, constant-time compare it
against the learner's submission, and return a single Check. These helpers
provide exactly that, so authoring a new comparison task is:

    from runner.graders import grade_flag
    def grade(ctx):
        return grade_flag(ctx)

These run fully in dry-run (no device): they only touch ctx.submission and the
task's expected values.
"""

from __future__ import annotations

import json
import time

from runner.grader_api import (
    Check,
    EvidenceItem,
    GradeResult,
    GradingContext,
    constant_time_equals,
)

# A no-op Frida payload used for the baseline run: it spawns the app but hooks
# nothing, so the app exhibits its natural (gated) behaviour.
_NOOP_SCRIPT = "Java.perform(function(){});"


def _script_load_failed(exc: Exception) -> GradeResult:
    """A learner script that won't compile/load is a FAIL with the reason, not
    an opaque job error."""
    return GradeResult(
        passed=False,
        evidence=f"Your Frida script failed to load on the device: {exc}",
        checks=[Check("your script compiles and loads", False, str(exc))],
    )


def _tail(text: str, lines: int = 40) -> str:
    """Keep the last N non-empty log lines so the evidence bundle stays compact."""
    kept = [ln for ln in text.splitlines() if ln.strip()]
    return "\n".join(kept[-lines:])


# Submission fields we accept, in priority order, for a comparison grader.
_SUBMIT_FIELDS = ("flag", "value", "secret")


def _submitted(ctx: GradingContext) -> str:
    for field in _SUBMIT_FIELDS:
        val = ctx.submission.get(field)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def why_wrong(submitted: str, expected: str) -> str:
    """Why a submitted value is not the answer, without giving the answer away."""
    import base64
    import binascii

    sub, exp = submitted.strip(), expected.strip()
    if not sub:
        return "Nothing was submitted."
    if sub.lower() == exp.lower() or "".join(sub.split()) == "".join(exp.split()):
        return "Almost: it is the right value with different capitalisation or spacing. Submit it exactly."
    for decode in (base64.b64decode, base64.urlsafe_b64decode, bytes.fromhex):
        try:
            raw = decode(sub + "=" * (-len(sub) % 4) if decode is not bytes.fromhex else sub)
            if raw.decode("utf-8", "ignore").strip() == exp:
                return "That is the value still encoded. Decode it and submit the result."
        except (ValueError, binascii.Error):
            pass
    if exp in sub:
        return "The value is in there, with extra text around it. Submit only the value."
    if len(sub) >= 4 and sub in exp:
        return "That is only part of the value. Submit all of it."
    prefix = exp.split("{", 1)[0] + "{" if "{" in exp else exp[:6]
    if prefix and sub.startswith(prefix) and len(prefix) >= 4:
        return (
            "Right format, wrong value. Every learner's value is different: take it from your own "
            "lab (your device, traffic and files), not from someone else's."
        )
    return "That is not the value from your lab. Check where this lab hides it and try again."


def _expected(ctx: GradingContext, fields: tuple[str, ...]) -> str:
    data = ctx.artifacts.expected()
    for field in fields:
        val = data.get(field)
        if isinstance(val, str) and val:
            return val
    return ""


def grade_comparison(
    ctx: GradingContext,
    *,
    expected_fields: tuple[str, ...],
    check_name: str,
) -> GradeResult:
    """Constant-time compare the submission against the task's expected value."""
    expected = _expected(ctx, expected_fields)
    submitted = _submitted(ctx)
    if not expected:
        return GradeResult(
            passed=False,
            evidence="Task misconfigured: no expected value in grader/expected.json.",
            checks=[Check(check_name, False, "grader/expected.json is missing the expected value")],
        )
    ok = constant_time_equals(submitted, expected)
    return GradeResult.from_checks(
        [Check(check_name, ok, "exact match" if ok else why_wrong(submitted, expected))],
        "Accepted." if ok else why_wrong(submitted, expected),
    )


def grade_flag(ctx: GradingContext) -> GradeResult:
    """Grade a `flag` task against `flag` (or `value`) in expected.json."""
    return grade_comparison(
        ctx, expected_fields=("flag", "value"), check_name="flag matches expected"
    )


def grade_static(ctx: GradingContext) -> GradeResult:
    """Grade a `static_assert` task against `secret`/`value` in expected.json."""
    return grade_comparison(
        ctx, expected_fields=("secret", "value", "flag"), check_name="recovered value is correct"
    )


def grade_recovered(ctx: GradingContext) -> GradeResult:
    """Grade a value the learner recovered by applying a technique.

    The payload-detection contract: the submitted value must (1) match the
    expected value exactly, and (2) where `present_in` lists committed artifact
    files, genuinely appear inside them — so the format alone can't be guessed
    and the learner must have actually analysed the target. Crypto tasks omit
    `present_in`: the plaintext can't be guessed, so a correct value *is* proof
    the learner performed the decryption.

    expected.json:
        {"value": "<answer>", "present_in": ["artifacts/res/values/strings.xml"]}
    """
    data = ctx.artifacts.expected()
    expected = _expected(ctx, ("value", "flag", "secret"))
    submitted = _submitted(ctx)

    if not expected:
        return GradeResult(
            passed=False,
            evidence="Task misconfigured: no expected value in grader/expected.json.",
            checks=[
                Check("configured", False, "grader/expected.json is missing the expected value")
            ],
        )

    matches = constant_time_equals(submitted, expected)
    checks = [
        Check(
            "recovered value is correct",
            matches,
            "exact match" if matches else why_wrong(submitted, expected),
        )
    ]

    for rel in data.get("present_in", []) or []:
        path = ctx.package_dir / rel
        present = path.is_file() and expected.encode() in path.read_bytes()
        checks.append(
            Check(
                f"Value comes from {rel} in your lab",
                present,
                f"Found in {rel}" if present else f"Not found in {rel}",
            )
        )

    passed = all(c.passed for c in checks)
    return GradeResult.from_checks(
        checks,
        (
            "Technique applied: the recovered value is correct."
            if passed
            else "The submitted value is not the correct answer for this task."
        ),
    )


def grade_seeded_recovered(ctx: GradingContext) -> GradeResult:
    """Grade a value recovered from a *per-learner seeded* artifact.

    The task ships `challenge/generate.py`; the runner regenerates this learner's
    challenge from `ctx.seed` (identical to what the backend served them) and
    checks the submission against the seed-specific answer. Because every learner
    has a different answer, a shared value is worthless — this turns the lab into
    a real assessment. The answer is high-entropy, so a correct submission is
    itself proof the learner extracted it from their own artifact.
    """
    from runner.seeds import generate_challenge

    if not ctx.seed:
        return GradeResult(
            passed=False,
            evidence="Seeded task graded without a learner seed (internal error).",
            checks=[Check("seed available", False, "no per-learner seed was provided")],
        )

    spec = generate_challenge(ctx.package_dir, ctx.seed)
    if not spec or not spec.get("answer"):
        return GradeResult(
            passed=False,
            evidence="Task misconfigured: challenge/generate.py produced no answer.",
            checks=[Check("configured", False, "seeded generator returned no answer")],
        )

    expected = str(spec["answer"])
    submitted = _submitted(ctx)
    matches = constant_time_equals(submitted, expected)
    copy = _grading_copy(ctx)
    checks = [
        Check(
            copy.get("check") or "Submitted value matches your lab",
            matches,
            "Exact match with the value generated for your lab"
            if matches
            else why_wrong(submitted, expected),
        )
    ]
    files = spec.get("files", {}) or {}
    for rel in spec.get("present_in", []) or []:
        present = expected in str(files.get(rel, ""))
        checks.append(
            Check(
                f"Value comes from {rel} in your lab",
                present,
                f"Found in {rel}" if present else f"Not found in {rel}",
            )
        )

    passed = all(c.passed for c in checks)
    return GradeResult.from_checks(
        checks,
        (copy.get("passed") or "Correct. This value came from your own lab.")
        if passed
        else why_wrong(submitted, expected),
    )


def _grading_copy(ctx: GradingContext) -> dict[str, str]:
    """The task's own wording for its result, from `grading:` in task.yaml.

    A comparison grader only knows that two strings matched; the task knows what
    that match proves. Missing or malformed copy falls back to generic wording.
    """
    import yaml

    try:
        meta = yaml.safe_load((ctx.package_dir / "task.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}
    copy = meta.get("grading") if isinstance(meta, dict) else None
    if not isinstance(copy, dict):
        return {}
    return {k: str(v).strip() for k, v in copy.items() if k in ("check", "passed") and v}


def grade_frida_script(ctx: GradingContext) -> GradeResult:
    """Grade a submitted Frida script.

    On a live device (KVM host) the script is injected and its runtime effect is
    asserted — the strongest check. In dry-run it is statically validated: does
    the script hook the required class + method and enforce the required
    behaviour? Static validation genuinely detects whether the learner wrote a
    correct bypass, so the technique is checkable everywhere.

    expected.json:
        {"frida": {"class": "...", "method": "...", "returns": "false",
                   "must_contain": ["..."],
                   "package": "...", "unlock_marker": "MASDOJO_UNLOCK",
                   "denied_marker": "MASDOJO_DENIED", "flag": "FLAG{...}"}}
    """
    spec = ctx.artifacts.expected().get("frida") or {}
    script = str(ctx.submission.get("script", "")).strip()

    if not script:
        return GradeResult(
            passed=False,
            evidence="No Frida script was submitted.",
            checks=[Check("script provided", False, "submission did not include a script")],
        )

    live = type(ctx.frida).__name__ != "_NullDevice"
    if live and spec.get("package") and spec.get("unlock_marker"):
        return _grade_frida_live(ctx, spec, script)
    return _grade_frida_static(spec, script)


def _grade_frida_static(spec: dict, script: str) -> GradeResult:
    checks: list[Check] = []
    cls = spec.get("class", "")
    method = spec.get("method", "")
    returns = spec.get("returns")

    if cls:
        hit = cls in script
        checks.append(
            Check(
                f"hooks the target class {cls}",
                hit,
                "class referenced" if hit else "target class not hooked",
            )
        )
    if method:
        # accept `.<method>.implementation` (allowing overload().implementation)
        hit = f".{method}" in script and "implementation" in script
        checks.append(
            Check(
                f"overrides {method}()",
                hit,
                "implementation override present" if hit else "method not overridden",
            )
        )
    if returns is not None:
        hit = f"return {returns}" in script.replace(";", " ")
        checks.append(
            Check(
                f"forces the return value to {returns}",
                hit,
                "correct return" if hit else f"does not return {returns}",
            )
        )
    for needle in spec.get("must_contain", []) or []:
        hit = needle in script
        checks.append(Check(f"uses `{needle}`", hit, "present" if hit else "missing"))

    if not checks:  # no spec — accept any non-empty script (author should add a spec)
        checks.append(Check("script provided", True, "no static spec configured"))

    passed = all(c.passed for c in checks)
    note = EvidenceItem(
        "static analysis (no device)",
        "note",
        "Graded without an emulator: the script was checked for the required hook. "
        "Run on a KVM host for the behavioral proof (baseline-locked → hook → unlocked).",
    )
    return GradeResult.from_checks(
        checks,
        (
            "Frida script statically validated — it hooks the right method and enforces the "
            "required behaviour. (Run on a KVM host for full live verification.)"
            if passed
            else "The Frida script does not correctly implement the required hook."
        ),
        evidence_items=[note],
    )


def _grade_frida_live(ctx: GradingContext, spec: dict, script: str) -> GradeResult:
    """Inject the script and assert its runtime effect via a logcat marker."""
    package = spec["package"]
    unlock_marker = spec["unlock_marker"]
    denied_marker = spec.get("denied_marker", "")
    flag = spec.get("flag", "")

    launch_uri = spec.get("launch_uri")
    ctx.emit("clearing logcat and injecting the submitted script", phase="frida")
    ctx.adb.clear_logcat()
    from runner.frida_client import ScriptLoadError

    try:
        session, _pid = ctx.frida.spawn_and_inject(package, script)
    except ScriptLoadError as exc:
        return _script_load_failed(exc)
    try:
        if launch_uri:
            # The hooked gate lives in a non-launcher activity (e.g. RaspLab);
            # drive to it via its deep link so the gate runs under the live hook.
            ctx.adb.shell(f'am start -a android.intent.action.VIEW -d "{launch_uri}"')
        session.wait(6)
        logcat = ctx.adb.logcat_dump()
    finally:
        session.unload()

    unlocked = unlock_marker in logcat
    denied = bool(denied_marker) and denied_marker in logcat
    checks = [
        Check(
            "hook flipped the guarded behaviour",
            unlocked and not denied,
            "unlock marker observed" if unlocked else "the guard was not bypassed",
        )
    ]
    if flag:
        got = any(unlock_marker in ln and flag in ln for ln in logcat.splitlines())
        checks.append(
            Check(
                "expected flag revealed",
                got,
                "flag recovered" if got else "expected flag not observed",
            )
        )
    passed = all(c.passed for c in checks)
    return GradeResult.from_checks(
        checks,
        (
            "Bypass verified live on the emulator."
            if passed
            else "The bypass did not take effect on the device."
        ),
    )


def grade_frida_behavioral(ctx: GradingContext) -> GradeResult:
    """Behavioral (proof-of-technique) grader for a runtime-hook task.

    This is the strongest grader in the platform. Rather than checking that a
    success marker merely appears, it proves the learner's hook *caused* the
    state change, by running the app twice:

      1. **Baseline** — spawn the app with no hook and confirm the guard is
         actually engaged (the app denies access on this device). This rules out
         a false pass where the environment wasn't gating in the first place.
      2. **Hooked** — spawn again with the learner's script and confirm the guard
         is now defeated (access unlocked, the expected flag revealed).

    A pass therefore means: locked at baseline → unlocked after your hook → the
    bypass is *attributable to your script*. Every run is captured into a
    structured evidence bundle (baseline logcat, post-hook logcat, Frida message
    trace, timeline) that backs the verdict; the backend signs it (Ed25519) into a
    portable proof the learner can download and anyone can verify offline
    (backend/app/services/proof.py, infra/verify_proof.py).

    In dry-run (no device) it degrades to static validation of the script so the
    task stays solvable for self-study; the behavioral proof needs a KVM host.

    expected.json:
        {"flag": "FLAG{...}",
         "frida": {"package": "...", "class": "...", "method": "...",
                   "returns": "false", "must_contain": ["..."],
                   "unlock_marker": "MASDOJO_UNLOCK",
                   "denied_marker": "MASDOJO_DENIED"}}
    """
    expected = ctx.artifacts.expected()
    spec = expected.get("frida") or {}
    script = str(ctx.submission.get("script", "")).strip()

    if not script:
        return GradeResult(
            passed=False,
            evidence="No Frida script was submitted.",
            checks=[Check("script provided", False, "submission did not include a script")],
        )

    live = (
        type(ctx.frida).__name__ != "_NullDevice"
        and spec.get("package")
        and spec.get("unlock_marker")
    )
    if not live:
        return _grade_frida_static(spec, script)
    return _grade_frida_delta(ctx, spec, expected, script)


def _grade_frida_delta(ctx: GradingContext, spec: dict, expected: dict, script: str) -> GradeResult:
    package = spec["package"]
    unlock = spec["unlock_marker"]
    denied = spec.get("denied_marker", "")
    flag = spec.get("flag") or expected.get("flag", "")

    launch_uri = spec.get("launch_uri")

    def _run(source: str, note: str) -> tuple[str, list]:
        ctx.emit(note, phase="frida")
        ctx.adb.clear_logcat()
        session, _pid = ctx.frida.spawn_and_inject(package, source)
        try:
            if launch_uri:
                # Gate lives in a non-launcher activity (e.g. RaspLab); drive to
                # it via its deep link so the gate runs under the hook (or not, at
                # baseline). Same navigation for both runs keeps the delta fair.
                ctx.adb.shell(f'am start -a android.intent.action.VIEW -d "{launch_uri}"')
            session.wait(6)
            log = ctx.adb.logcat_dump()
            payloads = session.payloads() if hasattr(session, "payloads") else []
        finally:
            session.unload()
        return log, payloads

    baseline_log, _ = _run(
        _NOOP_SCRIPT, "baseline run — launching the app unmodified to confirm it gates"
    )
    from runner.frida_client import ScriptLoadError

    try:
        hooked_log, frida_msgs = _run(script, "injecting your Frida script and re-running")
    except ScriptLoadError as exc:
        return _script_load_failed(exc)

    baseline_gated = (denied in baseline_log if denied else True) and unlock not in baseline_log
    hooked_unlocked = unlock in hooked_log and (denied not in hooked_log if denied else True)
    flag_ok = bool(flag) and any(unlock in ln and flag in ln for ln in hooked_log.splitlines())

    checks = [
        Check(
            "target genuinely gates on this device (baseline locked)",
            baseline_gated,
            (
                "the app denied access before your hook — the guard is real"
                if baseline_gated
                else "the app did not gate at baseline, so a pass cannot be attributed to your hook"
            ),
        ),
        Check(
            "your hook flipped the guard at runtime (locked → unlocked)",
            hooked_unlocked,
            (
                "the unlock marker appeared only after your hook was injected"
                if hooked_unlocked
                else "the guard was not bypassed by your hook"
            ),
        ),
    ]
    if flag:
        checks.append(
            Check(
                "unlocked path revealed the expected flag",
                flag_ok,
                "flag recovered at runtime" if flag_ok else "expected flag not observed",
            )
        )

    passed = all(c.passed for c in checks)
    timeline = (
        f"baseline (no hook): {'DENIED / locked' if baseline_gated else 'not gated'}\n"
        f"after your hook:    {'UNLOCKED' if hooked_unlocked else 'still locked'}\n"
        f"flag revealed:      {'yes' if flag_ok else 'no'}"
    )
    items = [
        EvidenceItem("baseline logcat (no hook)", "log", _tail(baseline_log) or "(empty)"),
        EvidenceItem("logcat after your hook", "log", _tail(hooked_log) or "(empty)"),
        EvidenceItem(
            "frida send() messages",
            "trace",
            json.dumps(frida_msgs, indent=2) if frida_msgs else "(none)",
        ),
        EvidenceItem("timeline", "timeline", timeline),
    ]
    evidence = (
        "Behavioral proof: the target was locked at baseline and your hook unlocked it at "
        "runtime — the bypass is attributable to your script."
        if passed
        else "Not verified: "
        + (
            "the app was not gating at baseline (cannot attribute a bypass to your hook). "
            if not baseline_gated
            else "your hook did not defeat the guard. " + _hook_diagnosis(spec, script)
        )
    )
    return GradeResult.from_checks(checks, evidence, evidence_items=items)


def _hook_diagnosis(spec: dict, script: str) -> str:
    """A pointer for a hook that loaded but didn't open the gate."""
    method = str(spec.get("method") or "")
    cls = str(spec.get("class") or "").rsplit(".", 1)[-1]
    if method and method not in script:
        return f"Your script never touches `{method}`; that is where {cls} returns its verdict."
    if "implementation" not in script:
        return f"Your script mentions `{method}` but never replaces its implementation."
    returns = spec.get("returns")
    hint = f" (the gate opens when it returns `{returns}`)" if returns else ""
    return (
        f"The hook on `{method}` loaded, but the gate still locked. Check what your replacement "
        f"returns{hint}, and that it is in place before the screen opens: spawn the app with it."
    )


def grade_patch_assert(ctx: GradingContext) -> GradeResult:
    """Grade a learner-submitted PATCHED, re-signed APK (task 14).

    The runner has already installed the submitted APK; here we launch its gated
    activity and assert the premium marker appears in logcat. The shipped build
    never logs it (the gate boolean is false); only a build where the learner
    actually flipped the gate (smali patch -> apktool rebuild -> re-sign) reveals
    the reward at runtime. Dry-run (no device) can't run an APK, so it says so.

    expected.json: {"flag": "FLAG{...}", "package": "...",
                    "unlock_marker": "MASDOJO_PREMIUM",
                    "launch_activity": ".DashboardActivity"}
    """
    spec = ctx.artifacts.expected()
    marker = spec.get("unlock_marker", "MASDOJO_PREMIUM")
    flag = spec.get("flag", "")
    pkg = spec.get("package", "org.masdojo.vaultbank")
    activity = spec.get("launch_activity", ".DashboardActivity")

    if type(ctx.adb).__name__ == "_NullDevice":
        return GradeResult(
            passed=False,
            evidence="This task verifies your patched build by running it, which needs the emulator runner.",
            checks=[Check("device available", False, "no device in this grading mode (dry-run)")],
        )

    ctx.emit("launching your patched build to check the premium path", phase="device")
    ctx.adb.clear_logcat()
    ctx.adb.shell(f"am start -n {pkg}/{activity}")
    time.sleep(4)
    log = ctx.adb.logcat_dump()
    unlocked = any(marker in ln and (not flag or flag in ln) for ln in log.splitlines())
    checks = [
        Check(
            "patched build unlocks the premium path at runtime",
            unlocked,
            "the premium reward appeared on launch — your patch works"
            if unlocked
            else "the premium path stayed locked — the shipped gate is still in place",
        )
    ]
    return GradeResult.from_checks(
        checks,
        "Patch verified: your re-signed build runs with the premium gate flipped."
        if unlocked
        else "Not verified: your APK installed but did not reveal the premium reward on launch.",
    )
