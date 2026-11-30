# 101-full-chain - Full Chain Capstone

**Grader type:** `flag` · **MASVS:** MASVS-STORAGE-1, MASVS-NETWORK-2, MASVS-AUTH-1, MASVS-RESILIENCE-1 · status: **implemented**

This task is fully implemented and CI-guarded. Its objective, MASVS/MASTG
mapping, difficulty, and prerequisites live in `task.yaml`; the payload-detection
grader that verifies a submission is `grader/grade.py` (success type: `flag`), and
the escalating hints plus full walkthrough are under `hints/`.

Per the repo's derive-the-answer principle, no learner-visible file (artifact,
hint tier 1–3, or decompiled snippet) contains the answer verbatim - the learner
must apply the technique to recover it. The task is **seeded per learner**:
`challenge/generate.py` derives each learner's files and answer from their seed
(and, for the live API, the install's secret `INSTALL_SALT`), so no answer is
committed anywhere and a value from another learner never passes.
