"""Curriculum integrity guards — run in CI so coverage can't silently regress.

Enforces:
  - a task marked grader_status: implemented must NOT still contain the scaffold
    sentinel (and vice-versa) — no "claims implemented but ships the stub";
  - implemented comparison tasks (flag/static_assert) ship a grader/expected.json;
  - the prerequisite graph is complete (no dangling ids) and acyclic.
"""

from __future__ import annotations

from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
TASKS = REPO / "tasks"
SENTINEL = "TODO: implement grader"
COMPARISON_TYPES = {"flag", "static_assert"}


def _packages():
    return [p.parent for p in sorted(TASKS.glob("*/task.yaml")) if not p.parent.name.startswith("_")]


def _meta(pkg: Path) -> dict:
    return yaml.safe_load((pkg / "task.yaml").read_text(encoding="utf-8")) or {}


def test_implemented_status_matches_grader():
    problems = []
    for pkg in _packages():
        meta = _meta(pkg)
        declared = meta.get("grader_status")
        grade_py = pkg / "grader" / "grade.py"
        has_sentinel = grade_py.is_file() and SENTINEL in grade_py.read_text(encoding="utf-8")
        if declared == "implemented" and has_sentinel:
            problems.append(f"{pkg.name}: grader_status=implemented but grade.py still has the TODO sentinel")
        if declared == "todo" and grade_py.is_file() and not has_sentinel:
            problems.append(f"{pkg.name}: grader_status=todo but grade.py has no sentinel (looks implemented)")
    assert not problems, "grader status drift:\n  " + "\n  ".join(problems)


def test_implemented_comparison_tasks_have_expected_json():
    problems = []
    for pkg in _packages():
        meta = _meta(pkg)
        # Seeded tasks derive the answer from challenge/generate.py, not a static
        # expected.json — exempt them.
        if (pkg / "challenge" / "generate.py").is_file():
            continue
        if meta.get("grader_status") == "implemented" and meta.get("success_type") in COMPARISON_TYPES:
            if not (pkg / "grader" / "expected.json").is_file():
                problems.append(f"{pkg.name}: implemented {meta.get('success_type')} task missing grader/expected.json")
    assert not problems, "missing expected.json:\n  " + "\n  ".join(problems)


def test_prereq_dag_is_complete_and_acyclic():
    metas = {p.name: _meta(p) for p in _packages()}
    ids = {m["id"] for m in metas.values()}

    dangling = []
    graph = {}
    for m in metas.values():
        graph[m["id"]] = list(m.get("prereqs", []))
        for pr in m.get("prereqs", []):
            if pr not in ids:
                dangling.append(f"{m['id']} -> {pr}")
    assert not dangling, "dangling prereqs: " + ", ".join(dangling)

    # cycle detection
    WHITE, GREY, BLACK = 0, 1, 2
    color = {k: WHITE for k in graph}
    cycle = []

    def visit(node):
        color[node] = GREY
        for nxt in graph.get(node, []):
            if color[nxt] == GREY:
                cycle.append(f"{node} -> {nxt}")
                return True
            if color[nxt] == WHITE and visit(nxt):
                return True
        color[node] = BLACK
        return False

    assert not any(visit(n) for n in graph if color[n] == WHITE), f"prereq cycle: {cycle}"


# ── The talk's guarantees, enforced ──────────────────────────────────────────
# "Every answer is per learner, and there is nothing to copy": any task graded
# on a submitted VALUE must be seeded per learner, and the public repo must not
# hold its answer. Technique tasks (frida_assert / patch_assert) are graded on
# behaviour on the device, so a copied value can't pass them anyway.
_VALUE_GRADED = {"flag", "static_assert", "network_assert"}


def _implemented_tasks():
    import yaml

    root = Path(__file__).resolve().parents[2] / "tasks"
    for y in sorted(root.glob("[0-9]*/task.yaml")):
        meta = yaml.safe_load(y.read_text())
        if meta.get("grader_status") == "implemented":
            yield y.parent, meta


def test_every_value_graded_task_is_seeded_per_learner():
    unseeded = [
        pkg.name
        for pkg, meta in _implemented_tasks()
        if meta["success_type"] in _VALUE_GRADED
        and not (pkg / "challenge" / "generate.py").is_file()
    ]
    assert not unseeded, f"value-graded tasks without a per-learner seed: {unseeded}"


def test_no_value_graded_answer_is_committed():
    import json

    leaks = []
    for pkg, meta in _implemented_tasks():
        exp = pkg / "grader" / "expected.json"
        if meta["success_type"] in _VALUE_GRADED and exp.is_file():
            data = json.loads(exp.read_text())
            if any(k in data for k in ("value", "flag", "secret", "device_token")):
                leaks.append(pkg.name)
    assert not leaks, f"answer keys committed for value-graded tasks: {leaks}"


def test_lab_missions_are_well_formed():
    """Every lab.yaml parses, has steps with titles, valid tools/checks, and ends in a solved check."""
    import yaml

    tools = {"device", "terminal", "proxy", "files"}
    checks = {"proxy", "foreground", "frida", "terminal", "solved"}
    for lab in sorted(TASKS.glob("*/lab.yaml")):
        doc = yaml.safe_load(lab.read_text())
        steps = doc.get("steps") or []
        assert len(steps) >= 3, f"{lab}: needs at least 3 steps"
        for s in steps:
            assert s.get("title"), f"{lab}: step without a title"
            assert s.get("tool") in tools | {None}, f"{lab}: bad tool {s.get('tool')}"
            if s.get("check"):
                assert s["check"].get("type") in checks, f"{lab}: bad check {s['check']}"
        assert (steps[-1].get("check") or {}).get("type") == "solved", f"{lab}: last step must be the submission"


def test_curriculum_yaml_is_the_source_of_order():
    """tasks/curriculum.yaml lists every task once, and each task.yaml agrees with it."""
    import yaml

    cur = yaml.safe_load((TASKS / "curriculum.yaml").read_text())
    listed = [t for m in cur["modules"] for t in m["tasks"]]
    on_disk = sorted(p.parent.name for p in TASKS.glob("[0-9]*/task.yaml"))
    assert sorted(listed) == on_disk, "curriculum.yaml must list every task exactly once"
    prev = None
    for m in cur["modules"]:
        assert m.get("name") and m.get("story"), f"module {m['id']} needs a name and a story"
        beats = m.get("beats") or {}
        assert set(beats) == set(m["tasks"]), f"module {m['id']}: every task needs exactly one story beat"
        for i, tid in enumerate(m["tasks"], start=1):
            meta = yaml.safe_load((TASKS / tid / "task.yaml").read_text())
            assert str(meta["module"]) == m["id"], f"{tid}: module {meta['module']} != {m['id']}"
            assert meta["order_index"] == i, f"{tid}: order_index {meta['order_index']} != {i}"
            assert meta.get("prereqs", []) == ([prev] if prev else []), f"{tid}: prereq should be {prev}"
            prev = tid
