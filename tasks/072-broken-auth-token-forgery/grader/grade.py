"""Grader for 072-broken-auth-token-forgery — per-learner seeded (live vulnapi).

vulnapi releases a flag derived from the learner's own lab handle and the
install's secret INSTALL_SALT; the grader regenerates the same value from this
learner's seed. The flag is in no file and differs per learner.
"""
from __future__ import annotations

from runner.graders import grade_seeded_recovered


def grade(ctx):
    return grade_seeded_recovered(ctx)
