"""Dry-run tests for the grader framework: loading, context, pass/fail.

These run without an emulator (RUNNER_DRY_RUN), proving the grading contract and
the flag/static_assert path end to end.
"""

from __future__ import annotations

import json
import textwrap
from pathlib import Path

import pytest

from runner.grade_runner import GradeRunner, GraderLoadError

FLAG_GRADER = textwrap.dedent(
    """
    from runner.grader_api import Check, GradeResult, GradingContext, constant_time_equals

    def grade(ctx: GradingContext) -> GradeResult:
        expected = ctx.artifacts.expected().get("flag", "")
        submitted = ctx.submission.get("flag", "")
        ok = constant_time_equals(submitted, expected)
        check = Check(name="flag matches", passed=ok,
                      detail="correct flag" if ok else "flag did not match")
        return GradeResult.from_checks([check],
            evidence="Flag accepted." if ok else "Flag rejected.")
    """
)


def _make_task(root: Path, *, success_type: str, grader: str, expected: dict) -> Path:
    pkg = root / "task-001"
    (pkg / "grader").mkdir(parents=True)
    (pkg / "app").mkdir(parents=True)
    (pkg / "task.yaml").write_text(
        f"id: task-001\ntitle: T\nsuccess_type: {success_type}\ndifficulty: 1\n"
    )
    (pkg / "grader" / "grade.py").write_text(grader)
    (pkg / "grader" / "expected.json").write_text(json.dumps(expected))
    return pkg


def test_flag_grader_passes_on_correct_submission(tmp_path: Path):
    pkg = _make_task(tmp_path, success_type="flag", grader=FLAG_GRADER,
                     expected={"flag": "FLAG{hello}"})
    result = GradeRunner(emulator=None).grade(pkg, {"flag": "FLAG{hello}"})
    assert result.passed is True
    assert result.checks[0].passed is True
    assert "accepted" in result.evidence.lower()


def test_flag_grader_fails_on_wrong_submission(tmp_path: Path):
    pkg = _make_task(tmp_path, success_type="flag", grader=FLAG_GRADER,
                     expected={"flag": "FLAG{hello}"})
    result = GradeRunner(emulator=None).grade(pkg, {"flag": "FLAG{nope}"})
    assert result.passed is False
    assert result.checks[0].passed is False


def test_missing_grader_for_device_type_raises(tmp_path: Path):
    # A device-driven task with no grade.py can't be graded generically.
    pkg = tmp_path / "empty"
    (pkg).mkdir()
    (pkg / "task.yaml").write_text("id: empty\nsuccess_type: frida_assert\n")
    with pytest.raises(GraderLoadError):
        GradeRunner(emulator=None).grade(pkg, {})


def test_missing_grader_for_flag_uses_generic(tmp_path: Path):
    # An authored flag task ships no grade.py; the built-in generic grader runs
    # against the DB answer key (expected_override).
    pkg = tmp_path / "authored"
    (pkg).mkdir()
    (pkg / "task.yaml").write_text("id: authored\nsuccess_type: flag\n")
    ok = GradeRunner(emulator=None).grade(
        pkg, {"flag": "FLAG{x}"}, expected_override={"value": "FLAG{x}"}
    )
    assert ok.passed is True
    bad = GradeRunner(emulator=None).grade(
        pkg, {"flag": "FLAG{wrong}"}, expected_override={"value": "FLAG{x}"}
    )
    assert bad.passed is False


def test_grader_must_return_grade_result(tmp_path: Path):
    bad = "def grade(ctx):\n    return 'nope'\n"
    pkg = _make_task(tmp_path, success_type="flag", grader=bad, expected={})
    with pytest.raises(GraderLoadError):
        GradeRunner(emulator=None).grade(pkg, {})


def test_unsigned_patched_apk_is_a_clean_fail(tmp_path: Path, monkeypatch):
    """A learner upload the device refuses (e.g. forgot to re-sign) must be a
    FAIL with the reason, not an opaque job error (found live on the AVD)."""
    from runner import grade_runner as gr
    from runner.adb import AdbError

    import dataclasses

    monkeypatch.setattr(gr, "config", dataclasses.replace(gr.config, dry_run=False))
    pkg = _make_task(tmp_path, success_type="patch_assert", grader=FLAG_GRADER, expected={})
    apk = tmp_path / "upload.apk"
    apk.write_bytes(b"PK")

    class _Adb:
        def install(self, *_a, **_k):
            raise AdbError("Failure [INSTALL_PARSE_FAILED_NO_CERTIFICATES: ...]")

    class _Emu:
        adb = _Adb()

        def restore_snapshot(self):
            pass

    res = GradeRunner(emulator=_Emu()).grade(pkg, {}, apk_override=apk)
    assert res.passed is False
    assert "re-sign" in res.evidence
    assert "NO_CERTIFICATES" in res.checks[0].detail
