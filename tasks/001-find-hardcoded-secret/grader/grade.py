"""Grader for 001 — Find the Hardcoded API Secret (per-learner seeded).

The learner's personal APK carries an API key derived from their seed; the
grader regenerates it and compares. A key from the shared APK, the public repo,
or another learner's copy fails.
"""
from __future__ import annotations

from runner.graders import grade_seeded_recovered


def grade(ctx):
    return grade_seeded_recovered(ctx)
