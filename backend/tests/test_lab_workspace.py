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


def test_proxy_check_needs_the_learner_to_open_the_request(flows):
    steps = [{"title": "s", "check": {"type": "proxy", "method": "POST", "path": "^/api/v1/enroll"}}]
    flows.append(_flow(id=1, ts=50.0))
    flows.append(_flow(id=2, ts=70.0))
    # The app sent it on its own: not the learner's doing yet.
    assert lab_steps.evaluate(steps, since=60.0, solved=False, probe=None)[0]["done"] is False
    # Opening a request from before the session doesn't count either.
    assert lab_steps.evaluate(steps, 60.0, False, None, viewed={1})[0]["done"] is False
    assert lab_steps.evaluate(steps, 60.0, False, None, viewed={2})[0]["done"] is True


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
    probe = {"foreground": "org.masdojo.pulse", "frida": True}
    # Fresh lab: the lab launched the app and frida-server runs, but the learner did nothing.
    out = lab_steps.evaluate(steps, 0, False, probe)
    assert [s["done"] for s in out] == [False, False, False, False]
    out = lab_steps.evaluate(steps, 0, True, probe, terminal=lambda: "  PID  Name\n 4242  VaultBank", touched=True)
    assert [s["done"] for s in out] == [True, True, True, False]
    assert out[3]["tool"] is None and out[3]["auto"] is False


@pytest.mark.parametrize("bad", ["", "/etc/passwd", "../x.apk", "a/../../b", "x'; rm -rf /", "a\nb"])
def test_read_file_rejects_paths_outside_workspace(bad):
    with pytest.raises(ValueError):
        lab_workspace.read_file("c", 1, "14-patch-rebuild-resign", bad, 10)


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


def test_command_steps_tick_on_their_output():
    steps = [{"title": "pull", "cmd": "adb pull $(adb shell pm path org.x | cut -d: -f2) app.apk"}]
    assert lab_steps.evaluate(steps, 0, False, None, terminal=lambda: "")[0] == {
        "title": "pull", "body": "", "tool": None, "cmd": steps[0]["cmd"], "auto": True, "done": False}
    out = lab_steps.evaluate(steps, 0, False, None, terminal=lambda: "/data/app/base.apk: 1 file pulled. 9.1 MB/s")
    assert out[0]["done"] is True
    plain = [{"title": "think", "body": "no command"}]
    assert lab_steps.evaluate(plain, 0, False, None)[0]["auto"] is False


def test_workspace_write_refuses_escapes(monkeypatch):
    from app.services import lab_workspace

    calls = []
    monkeypatch.setattr(lab_workspace, "_exec", lambda c, script, data=None: calls.append(script) or type("P", (), {"returncode": 0})())
    lab_workspace.write_file("lab", 10, "041-x", "hooks/script.js", b"console.log(1)")
    assert calls and "/work/10/041-x" in calls[0]
    for bad in ("../x.js", "/etc/passwd", "a/../../b", "it's.js"):
        try:
            lab_workspace.write_file("lab", 10, "041-x", bad, b"")
        except ValueError:
            continue
        raise AssertionError(bad)


def test_a_step_command_ticks_when_the_learner_runs_it():
    from app.services import lab_steps

    steps = [{"title": "Read the breadcrumb", "tool": "terminal", "cmd": "adb shell ls -la /sdcard/Download/"}]
    fresh = lab_steps.evaluate(steps, 0, False, None, terminal=lambda: "")
    assert fresh[0]["auto"] and not fresh[0]["done"]
    typed = "~ $ adb shell ls -la /sdcard/Download/\ntotal 0\n"
    assert lab_steps.evaluate(steps, 0, False, None, terminal=lambda: typed)[0]["done"]
    # argument order does not matter; another command does not count
    assert lab_steps.ran("adb logcat -d -s Tag", "~ $ adb logcat -s Tag -d\n")
    assert not lab_steps.ran("adb logcat -d -s Tag", "~ $ adb devices\n")
    # logcat output ticks it too
    out = "12-01 09:19:00.414  6863  6863 I Tag: hello\n"
    assert lab_steps.evaluate([{"title": "x", "cmd": "adb logcat -d -s Tag"}], 0, False, None, terminal=lambda: out)[0]["done"]


def test_a_step_command_can_be_run_piece_by_piece():
    from app.services import lab_steps

    cmd = "cat decompiled/BuildConfig.java crypto_params.txt"
    one_by_one = "~/031 $ cat decompiled/BuildConfig.java\n...\n~/031 $ cat crypto_params.txt\n...\n"
    assert lab_steps.ran(cmd, one_by_one)
    assert not lab_steps.ran(cmd, "~/031 $ cat decompiled/BuildConfig.java\n")
    inside = "~ $ adb shell\nemu64a:/ # ls -la /sdcard/Download/\n"
    assert lab_steps.ran("adb shell ls -la /sdcard/Download/", inside)


def test_steps_tick_however_the_learner_does_the_work():
    from app.services import lab_steps as L

    # any tool on the same files, any split, from inside adb shell
    assert L.ran("cat decompiled/A.java params.txt", "~/t $ less decompiled/A.java\n~/t $ vim params.txt\n")
    assert L.ran("IV=$(head -c16 blob.bin | xxd -p)", "~/t $ dd if=blob.bin of=iv bs=16 count=1\n")
    assert not L.ran("cat decompiled/A.java params.txt", "~/t $ ls\n")
    # a command with nothing recognisable is a manual step
    assert L._implied_check('KEY=$(python3 -c "print(1)") && echo "$KEY"') is None
    # frida: straight to a script counts as frida seeing the device
    step = [{"title": "f", "check": {"type": "frida"}}]
    out = "~ $ frida -U -f org.x -l hook.js\nSpawned `org.x`. Resuming main thread!\n"
    assert L.evaluate(step, 0, False, None, terminal=lambda: out)[0]["done"]
    # foreground: started from the terminal instead of tapping
    fg = [{"title": "f", "check": {"type": "foreground", "package": "org.x"}}]
    assert L.evaluate(fg, 0, False, {"foreground": "org.x"}, terminal=lambda: "~ $ adb shell am start -n org.x/.A\n")[0]["done"]
    assert not L.evaluate(fg, 0, False, {"foreground": "org.x"}, terminal=lambda: "")[0]["done"]
    # an answer found outside the terminal counts once the lab is solved
    ans = [{"title": "a", "check": {"type": "terminal", "answer": True}}]
    assert L.evaluate(ans, 0, True, None, terminal=lambda: "", answer=lambda: "X")[0]["done"]
    assert not L.evaluate(ans, 0, False, None, terminal=lambda: "", answer=lambda: "X")[0]["done"]


def test_a_ticked_step_stays_ticked_when_its_evidence_is_gone(monkeypatch):
    from app.services import lab_bridge

    class R:
        sets: dict = {}

        def sadd(self, k, *v):
            self.sets.setdefault(k, set()).update(v)

        def smembers(self, k):
            return set(self.sets.get(k, set()))

        def expire(self, *a):
            pass

    monkeypatch.setattr(lab_bridge, "get_redis", lambda: R())
    assert lab_bridge.keep_done(7, {"adb sees the device"}) == {"adb sees the device"}
    # later the transcript was trimmed: nothing is evidenced now, the tick stays
    assert lab_bridge.keep_done(7, set()) == {"adb sees the device"}
    # another lab session starts clean
    assert lab_bridge.keep_done(8, set()) == set()


def test_a_step_needs_its_tool_to_succeed():
    from app.services import lab_steps as L

    pull = [{"title": "p", "cmd": "adb pull $(adb shell pm path org.x | cut -d: -f2) app.apk"}]
    # pm path inside $(...) is plumbing; typing the pull is not pulling
    assert not L.evaluate(pull, 0, False, None, terminal=lambda: "~ $ adb shell pm path org.x\npackage:/data/app/x/base.apk\n")[0]["done"]
    # a TTY pull ends with the transfer rate, not "1 file pulled"
    tty = "~ $ adb pull /data/app/x/base.apk app.apk\n[100%] /data/app/x/base.apk 134.9 MB/s (3791198 bytes in 0.027s)\n"
    assert L.evaluate(pull, 0, False, None, terminal=lambda: tty)[0]["done"]
    dec = [{"title": "d", "cmd": "apktool d -f app.apk -o app"}]
    failed = "~ $ apktool d -f app.apk -o app\nInput file (/w/app.apk) was not found or was not readable.\n"
    assert not L.evaluate(dec, 0, False, None, terminal=lambda: failed)[0]["done"]
    # a file named in a failed command doesn't count as read
    assert not L.ran("cat AndroidManifest.xml", "~ $ grep x AndroidManifest.xml\ngrep: AndroidManifest.xml: No such file or directory\n")


def test_session_review_lists_commands_failures_and_coaching():
    from app.services.lab_review import review

    t = (
        "~/t $ apktool d -f vaultbank.apk -o vb\n"
        "Input file (/w/vaultbank.apk) was not found or was not readable.\n"
        "~/t $ apktool d -f vaultbank.apk -o vb\n"
        "Input file (/w/vaultbank.apk) was not found or was not readable.\n"
        "~/t $ adb logcat -d\n" + "12-01 10:00:00.000 1 1 I X: y\n" * 3 +
        "~/t $ echo dGVzdA== | base64 -d\ntest\n"
    )
    r = review(t, [{"title": "a", "cmd": "apktool d x", "done": True}, {"title": "b", "done": False}])
    assert [c["ok"] for c in r["commands"]] == [False, False, True, True]
    assert r["commands"][0]["reason"] == "file or path not found"
    text = " ".join(f["text"] for f in r["feedback"])
    assert "failed more than once" in text and "Filter it" in text and "decoded in the terminal" in text
    assert r["summary"] == {"commands": 4, "failed": 2, "steps_done": 1, "steps_total": 2, "hints_used": 0}
    assert review("", [])["commands"] == []


def test_hosted_terminal_reuses_the_agent_device_without_a_pool(client, auth_headers, monkeypatch):
    """On a Mac there is no device pool; a hosted lab must still get a shell with
    the device, not a silent no-terminal fallback."""
    import app.api.lab as lab
    from app.services import docker_lab, instance_config

    from types import SimpleNamespace

    monkeypatch.setattr(instance_config, "lab_allow_device_hosted", lambda db: True)
    monkeypatch.setattr(instance_config, "effective_solo_mode", lambda db: False)
    monkeypatch.setattr(instance_config, "get_config", lambda db: SimpleNamespace(
        lab_emulator_adb_port=5037, lab_mem_limit="512m", lab_cpu_limit="1.5", lab_pids_limit=256
    ))
    monkeypatch.setattr(lab.device_pool, "allocate", lambda *a, **k: None)
    monkeypatch.setattr(lab.lab_bridge, "agent_status", lambda: {"serial": "emulator-5554", "device_online": True})

    seen = {}

    def fake_create(session_id, **kwargs):
        seen.update(kwargs)
        return "lab-session-x"

    monkeypatch.setattr(docker_lab, "ensure_session_container", fake_create)

    sess = SimpleNamespace(id=1, user_id=1, task_id="01-lab-setup-check", device_serial="emulator-5554")
    argv, notice = lab._resolve_command(sess, False, None)
    assert argv[:3] == ["docker", "exec", "-it"]
    # Hosted shell format matches solo: the task workspace as HOME.
    assert "/work/1/01-lab-setup-check" in argv[-1] and "--rcfile /etc/masdojo/bashrc" in argv[-1]
    assert "ANDROID_SERIAL=emulator-5554" in argv
    assert seen["network"] == "bridge" and seen["extra_hosts"] is True
    assert seen["adb_socket"].endswith(":5037")
    assert notice is None  # a working shell needs no banner
