"""Lab mission checks + the workspace file guard."""

from __future__ import annotations

import pytest

from app.services import lab_bridge, lab_steps, lab_workspace


def _flow(**kw):
    base = {"ts": 100.0, "method": "POST", "host": "10.0.2.2", "path": "/api/v1/enroll",
            "source": "device", "status": 200, "req_body": "code=X", "resp_body": "{}"}
    base.update(kw)
    return base


@pytest.fixture
def flows(monkeypatch):
    data: list[dict] = []
    monkeypatch.setattr(lab_bridge, "all_flows", lambda: data)
    return data


def test_proxy_check_matches_after_session_start(flows):
    steps = [{"title": "s", "check": {"type": "proxy", "method": "POST", "path": "^/api/v1/enroll"}}]
    flows.append(_flow(ts=50.0))
    assert lab_steps.evaluate(steps, since=60.0, solved=False, probe=None)[0]["done"] is False
    flows.append(_flow(ts=70.0))
    assert lab_steps.evaluate(steps, since=60.0, solved=False, probe=None)[0]["done"] is True


def test_proxy_check_source_and_held(flows):
    flows.append(_flow())
    rep = [{"title": "r", "check": {"type": "proxy", "path": "enroll", "source": "repeater"}}]
    held = [{"title": "h", "check": {"type": "proxy", "path": "enroll", "held": True}}]
    assert not lab_steps.evaluate(rep, 0, False, None)[0]["done"]
    assert not lab_steps.evaluate(held, 0, False, None)[0]["done"]
    flows.append(_flow(source="repeater", held=True))
    assert lab_steps.evaluate(rep, 0, False, None)[0]["done"]
    assert lab_steps.evaluate(held, 0, False, None)[0]["done"]


def test_bad_regex_never_matches(flows):
    flows.append(_flow())
    steps = [{"title": "x", "check": {"type": "proxy", "path": "(["}}]
    assert lab_steps.evaluate(steps, 0, False, None)[0]["done"] is False


def test_device_and_solved_checks():
    steps = [
        {"title": "a", "check": {"type": "foreground", "package": "org.masdojo.pulse"}},
        {"title": "b", "check": {"type": "frida"}},
        {"title": "c", "check": {"type": "solved"}},
        {"title": "d", "tool": "nonsense"},
    ]
    out = lab_steps.evaluate(steps, 0, True, {"foreground": "org.masdojo.pulse", "frida": False})
    assert [s["done"] for s in out] == [True, False, True, False]
    assert out[3]["tool"] is None and out[3]["auto"] is False


@pytest.mark.parametrize("bad", ["", "/etc/passwd", "../x.apk", "a/../../b", "x'; rm -rf /", "a\nb"])
def test_read_file_rejects_paths_outside_workspace(bad):
    with pytest.raises(ValueError):
        lab_workspace.read_file("c", 1, "012-patch-rebuild-resign", bad, 10)


def test_tar_skips_traversal():
    import io
    import tarfile

    blob = lab_workspace._tar({"ok.txt": b"1", "../evil": b"2", "/abs": b"3"})
    names = tarfile.open(fileobj=io.BytesIO(blob)).getnames()
    assert names == ["ok.txt", "abs"]


def test_terminal_answer_check_needs_the_learners_own_value():
    steps = [{"title": "decode", "check": {"type": "terminal", "answer": True}}]
    ev = lambda text, ans: lab_steps.evaluate(steps, 0, False, None, terminal=lambda: text, answer=lambda: ans)[0]["done"]  # noqa: E731
    assert ev("$ echo Y3JlZF8x | base64 -d\ncred_1\n", "cred_1") is True
    assert ev("$ echo nope | base64 -d\n", "cred_1") is False
    assert ev("cred_1", None) is False  # no seeded answer -> never ticks


def test_terminal_output_check():
    steps = [{"title": "id", "check": {"type": "terminal", "output": r"uid=0\(root\)"}}]
    assert lab_steps.evaluate(steps, 0, False, None, terminal=lambda: "uid=0(root) gid=0")[0]["done"]
    assert not lab_steps.evaluate(steps, 0, False, None, terminal=lambda: "uid=2000(shell)")[0]["done"]


def test_terminal_strips_ansi(monkeypatch):
    store: dict[str, str] = {}

    class R:
        def append(self, k, v): store[k] = store.get(k, "") + v
        def strlen(self, k): return len(store.get(k, ""))
        def get(self, k): return store.get(k)
        def set(self, k, v): store[k] = v
        def expire(self, *a): pass

    monkeypatch.setattr(lab_bridge, "get_redis", lambda: R())
    lab_bridge.record_terminal(7, "\x1b[38;5;48m$\x1b[0m cred_\x1b[1mX\x1b[0m\r\n")
    assert lab_bridge.terminal_text(7) == "$ cred_X\n"
