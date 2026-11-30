"""Grader for 031-decrypt-recovered-key — per-learner seeded.

Each learner gets different challenge files (challenge/generate.py), so the
grader regenerates THIS learner's answer from their seed; a value shared by
someone else never passes.
"""
from __future__ import annotations

from runner.graders import grade_seeded_recovered


def grade(ctx):
    return grade_seeded_recovered(ctx)
