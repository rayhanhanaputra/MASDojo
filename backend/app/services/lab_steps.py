"""Guided lab missions: the step-by-step flow for each task, with live checks.

Each task ships `lab.yaml`:

    briefing: "One paragraph that sets the scene."
    steps:
      - title: "Watch the app talk"
        body: "What to do and why (markdown-lite)."
        tool: proxy            # device | terminal | proxy | files : panel to focus
        cmd: "adb shell ..."   # optional; the UI can paste it into the terminal
        check:                 # optional; ticks the step automatically
          type: proxy          # proxy | foreground | frida | terminal | solved
          method: POST         #   proxy: regexes over the lab proxy's history
          path: "^/api/v1/telemetry"
          host: "..."
          source: repeater     #   proxy: only count requests the learner sent
          status: 200
          body: "..."          #   proxy: request or response body regex
          held: true           #   proxy: only count requests you held with intercept
          edited: true         #   proxy: only count intercepted+edited requests
          output: "regex"      #   terminal: regex over the terminal's output
          answer: true         #   terminal: the learner's own answer was printed

Steps without a check are ticked by the learner. The final "submit" step is
checked by a passed submission (type: solved).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable

import yaml
from loguru import logger

from app.core.config import settings
from app.services import lab_bridge


def _default_steps(task_id: str) -> dict | None:
    """A basic tool flow for tasks that don't ship lab.yaml yet, by grader type."""
    meta_file = Path(settings.tasks_dir) / task_id / "task.yaml"
    try:
        meta = yaml.safe_load(meta_file.read_text()) or {}
    except (OSError, yaml.YAMLError):
        return None
    pkg = meta.get("app_package") or "org.masdojo.vaultbank"
    kind = meta.get("success_type")
    on_device = {
        "title": "Look at the app on the device",
        "body": "The lab installed and launched the target. Use it on the phone to see the behaviour the objective describes.",
        "tool": "device",
        "check": {"type": "foreground", "package": pkg},
    }
    submit = {"title": "Submit", "body": "Submit from the panel below; the grader verifies it on the device.",
              "check": {"type": "solved"}}
    if meta.get("domain") == "api-dynamic":
        # The learner works the staging API straight from the terminal; no app
        # traffic is generated for these tasks, so proxy steps would never tick.
        steps = [
            {"title": "Reach the staging API", "tool": "terminal",
             "cmd": "curl -si http://localhost:8091/docs | head -5",
             "body": "The staging API answers on `localhost:8091` from your terminal. Its interactive docs list every route.",
             "check": {"type": "terminal", "output": r"HTTP/1\.[01] \d{3}|\{\s*\"(detail|openapi|status)\"|<title>"}},
            {"title": "Map its routes", "tool": "terminal",
             "cmd": "curl -s http://localhost:8091/openapi.json | jq '.paths | keys'",
             "body": "Read the OpenAPI document and note which routes take an identity or a token.",
             "check": {"type": "terminal", "output": r"\[\s*\"/|\"paths\"\s*:"}},
            {"title": "Test the objective and write it up", "tool": "terminal",
             "body": "Work the objective with `curl`. Keep the requests and responses that prove the finding."},
            submit,
        ]
    elif kind == "network_assert":
        steps = [
            on_device,
            {"title": "Find its requests in the proxy", "tool": "proxy",
             "body": "Open **Proxy → HTTP history**. Everything the phone sends over HTTP is there.",
             "check": {"type": "proxy", "path": "."}},
            {"title": "Work a request in Repeater", "tool": "proxy",
             "body": "Select a request, **send to repeater**, change it, and send it again.",
             "check": {"type": "proxy", "path": ".", "source": "repeater"}},
            submit,
        ]
    elif kind == "frida_assert":
        steps = [
            on_device,
            {"title": "Confirm frida sees the device", "tool": "terminal", "cmd": "frida-ps -U | head",
             "body": "frida-server is already running on the phone.", "check": {"type": "frida"}},
            {"title": "Find the code in the decompiled app", "tool": "terminal",
             "cmd": f"adb pull $(adb shell pm path {pkg} | head -1 | cut -d: -f2) app.apk && jadx -d src app.apk",
             "body": "Pull the installed APK and decompile it to locate the logic the objective is about."},
            {"title": "Write your script and run it live", "tool": "files",
             "cmd": f"frida -U -f {pkg} -l script.js",
             "body": "In **Files**, create `script.js` (frida API names autocomplete), save with Ctrl/⌘ S and press **Run**, "
                     "or run the command here to spawn the app with it. Watch the result on the phone. "
                     "When it works, pick the file under Submit."},
            submit,
        ]
    elif kind == "patch_assert":
        steps = [
            on_device,
            {"title": "Pull and decode the APK", "tool": "terminal",
             "cmd": f"adb pull $(adb shell pm path {pkg} | head -1 | cut -d: -f2) app.apk && apktool d app.apk -o app"},
            {"title": "Rebuild, align and sign", "tool": "terminal",
             "body": "`apktool b`, `zipalign`, a key from `keytool`, then `apksigner sign`. Put the result in `dist/`."},
            {"title": "Install it and check on the device", "tool": "terminal",
             "cmd": f"adb uninstall {pkg}; adb install -r dist/vaultbank-patched.apk"},
            submit,
        ]
    else:
        steps = [
            on_device,
            {"title": "Pull the app and decompile it", "tool": "terminal",
             "cmd": f"adb pull $(adb shell pm path {pkg} | head -1 | cut -d: -f2) app.apk && jadx -d src app.apk"},
            {"title": "Work through your task files", "tool": "files",
             "body": "Your files for this task are in the terminal's working directory."},
            submit,
        ]
    return {"briefing": str(meta.get("objective") or "").strip(), "steps": steps}


def load(task_id: str) -> dict | None:
    path = Path(settings.tasks_dir) / task_id / "lab.yaml"
    if not path.is_file():
        return _default_steps(task_id)
    try:
        doc = yaml.safe_load(path.read_text()) or {}
    except yaml.YAMLError as exc:
        logger.warning("bad lab.yaml for {}: {}", task_id, exc)
        return None
    steps = [s for s in (doc.get("steps") or []) if isinstance(s, dict) and s.get("title")]
    return {"briefing": str(doc.get("briefing") or "").strip(), "steps": steps}


def _rx(pattern: Any, value: Any) -> bool:
    if pattern is None:
        return True
    try:
        return re.search(str(pattern), str(value or ""), re.I | re.S) is not None
    except re.error:
        return False


def _flow_matches(chk: dict, f: dict, since: float) -> bool:
    if float(f.get("ts") or 0) < since:
        return False
    if chk.get("source") and f.get("source") != chk["source"]:
        return False
    if chk.get("edited") and not f.get("edited"):
        return False
    if chk.get("held") and not f.get("held"):
        return False
    if "status" in chk and int(f.get("status") or 0) != int(chk["status"]):
        return False
    if chk.get("body") is not None:
        if not (_rx(chk["body"], f.get("req_body")) or _rx(chk["body"], f.get("resp_body"))):
            return False
    return _rx(chk.get("method"), f.get("method")) and _rx(chk.get("path"), f.get("path")) and _rx(
        chk.get("host"), f.get("host")
    )


# Steps that give a command but no explicit check tick when the command's
# characteristic output shows up in the learner's terminal.
# What frida prints once it is attached to (or has spawned) an app.
_FRIDA_RAN = r"Spawned `|Attaching\.\.\.|\[\S+::[^\]]+\]->|Connected to"

_CMD_OUTPUT = [
    # Non-interactive adb says "1 file pulled"; on a TTY it shows progress and
    # ends with the transfer rate instead.
    (re.compile(r"\badb\b.*\bpull\b"), r"\d+ files? pulled|/s \(\d+ bytes in [\d.]+s\)"),
    (re.compile(r"\bapktool\s+(d|decode)\b"), r"I: (Baksmaling|Decoding|Copying|Loading resource)"),
    (re.compile(r"\bapktool\s+(b|build)\b"), r"I: Built apk|I: Building apk"),
    (re.compile(r"\bjadx\b"), r"INFO\s+-\s+done|processing \.\.\."),
    (re.compile(r"\bpm path\b"), r"package:/"),
    (re.compile(r"\bfrida-ps\b"), r"PID\s+Name"),
    (re.compile(r"\bfrida\s"), _FRIDA_RAN),
    (re.compile(r"\bcontent query\b"), r"Row: \d"),
    (re.compile(r"\bam start\b"), r"Starting: Intent"),
    (re.compile(r"\bam broadcast\b"), r"Broadcast completed"),
    (re.compile(r"http_proxy"), r"10\.0\.2\.2:\d+"),
    (re.compile(r"\bzipalign\b"), r"Verification succes"),
    (re.compile(r"\bdumpsys package\b"), r"versionName=|flags=\["),
    (re.compile(r"\blogcat\b"), r"(?m)^\d\d-\d\d \d\d:\d\d:\d\d\.\d+\s+\d+"),
]

# A shell prompt line: the workstation's `~/dir $ ` and the device's `emu64a:/ # `.
_PROMPT = re.compile(r"(?m)^(?:[~/]\S* \$|\S+:/\S* #) (.+)$")
_SEP = {"|", "||", "&&", ";"}


def _cmd_words(cmd: str) -> list[str]:
    """The words of a step's first command, the part a learner has to type.

    Shell plumbing (`$(...)`, redirects, quoted patterns) is dropped so a
    learner's equivalent spelling still counts."""
    words: list[str] = []
    raw = cmd.split()
    pattern_pending = bool(raw) and raw[0] in ("grep", "egrep", "rg")
    for w in raw:
        if w in _SEP:
            break
        if pattern_pending and words and not w.startswith("-"):
            # grep's pattern is the learner's choice; skip it (and, if quoted,
            # the rest of it), keep the files it searches.
            pattern_pending = w[0] in "'\"" and not (len(w) > 1 and w[-1] == w[0])
            continue
        if "*" in w and not w.startswith(("'", '"')):
            w = w.split("*", 1)[0]  # smali*/ -> smali: the folder still counts
        w = w.strip("'\"")
        if not w or w.startswith("-") or any(c in w for c in "$()<>`[]*\\^\"'") or w.startswith("2>"):
            continue  # flags are optional; plumbing and patterns vary
        words.append(w)
    return words


_FAILED = re.compile(
    r"No such file|was not found|not found or was not readable|cannot access|command not found|"
    r"Permission denied|^error:|^Error:|failed to stat|Exception in thread",
    re.M | re.I,
)


def _succeeded(transcript: str) -> list[str]:
    """The commands the learner ran whose output doesn't report a failure."""
    marks = list(_PROMPT.finditer(transcript))
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(transcript)
        if not _FAILED.search(transcript[m.end():end]):
            out.append(m.group(1))
    return out


def ran(cmd: str, transcript: str) -> bool:
    """Did the learner run this command, in their own way?

    Every argument (the files and targets; flags are optional) has to show up
    in something they ran, with any tool (`if=blob.bin` uses blob.bin), in any
    order and split over as many commands as they like: `cat a b` counts as `cat a` then `cat b`,
    `adb shell ls -la x` counts as `adb shell` followed by `ls x` inside the
    device shell."""
    words = _cmd_words(cmd)
    if not words:
        return False
    lines = [set(l.replace("'", " ").replace('"', " ").split()) for l in _succeeded(transcript)]
    typed = set().union(*lines) if lines else set()
    # The step's own program, unless the command opens with shell plumbing
    # (`IV=$(head ...)`): then any tool will do.
    first = cmd.split()[0].strip("'\"")
    prog, args = (words[0], words[1:]) if first == words[0] else (None, words)
    if not args:
        return bool(prog) and any(t == prog or t.endswith("/" + prog) for t in typed)
    # The files and targets are what matter; the tool used on them is the
    # learner's choice (`less a`, `vim a`, `dd if=a` all read a).
    return all(any(w in t for t in typed) for w in args)


def _implied_check(cmd: str | None) -> dict | None:
    """What ticks a step that only gives a command: the output of any tool in
    it, or the learner having run it their own way. None (a manual step) when
    there is nothing in the command a learner would recognisably type."""
    if not cmd:
        return None
    # Tools only used inside $(...) are plumbing (`adb pull $(adb shell pm path x)`):
    # their output says nothing about the step.
    outer = re.sub(r"\$\([^()]*\)", " ", cmd)
    outputs = [out for rx, out in _CMD_OUTPUT if rx.search(outer)]
    if not outputs and not _cmd_words(cmd):
        return None
    return {"type": "cmd", "cmd": cmd, "outputs": outputs}


def evaluate(
    steps: list[dict],
    since: float,
    solved: bool,
    probe: dict | None,
    terminal: Callable[[], str] | None = None,
    answer: Callable[[], str | None] | None = None,
    touched: bool = False,
    viewed: set[int] | None = None,
    serial: str | None = None,
) -> list[dict]:
    """Return steps with `auto` (has a check) and `done` (check satisfied).

    `terminal` / `answer` are lazy: the transcript and the learner's seeded
    answer are only fetched when a `terminal` check needs them.

    A step only ticks from something the LEARNER did in this lab session, never
    from what the lab does on its own: the lab launches the app (so `foreground`
    also needs the learner to have used the screen), frida-server is always up
    (so `frida` needs frida output in their terminal), and the app sends its
    startup traffic by itself (so a plain `proxy` match needs the learner to
    have opened that request; repeater / held / edited are learner actions)."""
    flows: list[dict] | None = None
    cache: dict[str, str | None] = {}

    def term() -> str:
        if "t" not in cache:
            cache["t"] = terminal() if terminal else ""
        return cache["t"] or ""

    def ans() -> str | None:
        if "a" not in cache:
            cache["a"] = answer() if answer else None
        return cache["a"]

    out = []
    for s in steps:
        chk = s.get("check") if isinstance(s.get("check"), dict) else _implied_check(s.get("cmd"))
        done = False
        if chk:
            kind = chk.get("type")
            if kind == "proxy":
                if flows is None:
                    flows = lab_bridge.all_flows(serial)
                # The learner opened it, or made it themselves (repeater,
                # intercept hold, an edit).
                done = any(
                    _flow_matches(chk, f, since)
                    and (
                        f.get("source") == "repeater"
                        or f.get("held")
                        or f.get("edited")
                        or int(f.get("id", -1)) in (viewed or set())
                    )
                    for f in flows
                )
            elif kind == "foreground" and probe:
                # Used the screen, or started / addressed the app from the terminal.
                pkg = str(chk.get("package") or "")
                typed = " ".join(_PROMPT.findall(term())) if not touched else ""
                done = probe.get("foreground") == pkg and (
                    touched or pkg in typed or bool(re.search(r"\bam start\b|\bmonkey\b", typed))
                )
            elif kind == "frida":
                done = bool(re.search(r"PID\s+Name|" + _FRIDA_RAN, term()))
            elif kind == "solved":
                done = solved
            elif kind == "cmd":
                # A tool with a known success output has to show it: typing a
                # command that failed (`apktool d` on a missing file) is not
                # the step. Without one, having run it their own way counts.
                text = term()
                outputs = chk.get("outputs") or []
                done = any(_rx(o, text) for o in outputs) if outputs else ran(str(chk.get("cmd") or ""), text)
            elif kind == "terminal":
                # output: regex over what the terminal printed (commands echo too).
                # answer: the learner's own seeded answer appeared, i.e. they
                # decoded / decrypted / extracted it in the terminal.
                text = term()
                done = bool(text) and (chk.get("output") is None or _rx(chk["output"], text))
                if chk.get("answer"):
                    # Decoded in the terminal, or anywhere else: a pass in this
                    # session means they had it.
                    a = ans()
                    done = solved or (done and bool(a) and a in text)

        out.append(
            {
                "title": str(s.get("title")),
                "body": str(s.get("body") or "").strip(),
                "tool": s.get("tool") if s.get("tool") in ("device", "terminal", "proxy", "files") else None,
                "cmd": str(s["cmd"]).strip() if s.get("cmd") else None,
                "auto": chk is not None,
                "done": done,
            }
        )
    return out
