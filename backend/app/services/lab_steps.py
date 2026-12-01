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
             "check": {"type": "terminal", "output": r"HTTP/1\.[01] \d{3}"}},
            {"title": "Map its routes", "tool": "terminal",
             "cmd": "curl -s http://localhost:8091/openapi.json | jq '.paths | keys'",
             "body": "Read the OpenAPI document and note which routes take an identity or a token.",
             "check": {"type": "terminal", "output": r"\[\s*\"/"}},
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
                     "When it works, paste the script into the submit box."},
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
_CMD_OUTPUT = [
    (re.compile(r"\badb\b.*\bpull\b"), r"\d+ files? pulled"),
    (re.compile(r"\bapktool\s+(d|decode)\b"), r"I: (Baksmaling|Decoding|Copying|Loading resource)"),
    (re.compile(r"\bapktool\s+(b|build)\b"), r"I: Built apk|I: Building apk"),
    (re.compile(r"\bjadx\b"), r"INFO\s+-\s+done|processing \.\.\."),
    (re.compile(r"\bpm path\b"), r"package:/"),
    (re.compile(r"\bfrida-ps\b"), r"PID\s+Name"),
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
    for w in cmd.split():
        if w in _SEP:
            break
        w = w.strip("'\"")
        if not w or any(c in w for c in "$()<>`[]*\\^\"'") or w.startswith("2>"):
            continue
        words.append(w)
    return words


def ran(cmd: str, transcript: str) -> bool:
    """Did the learner run this command, in their own way?

    The program has to have been run, and every argument has to show up in
    something they ran, in any order and split over as many commands as they
    like: `cat a b` counts as `cat a` then `cat b`, and `adb shell ls x` counts
    as `adb shell` followed by `ls x` inside the device shell."""
    words = _cmd_words(cmd)
    if not words:
        return False
    lines = [set(l.replace("'", " ").replace('"', " ").split()) for l in _PROMPT.findall(transcript)]
    if not any(words[0] in l for l in lines):
        return False
    typed = set().union(*lines) if lines else set()
    return all(w in typed for w in words[1:])
    for line in _PROMPT.findall(transcript):
        typed = set(line.replace("'", " ").replace('"', " ").split())
        if all(w in typed for w in words):
            return True
    return False


def _implied_check(cmd: str | None) -> dict | None:
    if not cmd:
        return None
    for rx, out in _CMD_OUTPUT:
        if rx.search(cmd):
            return {"type": "terminal", "output": out}
    return {"type": "ran", "cmd": cmd}


def evaluate(
    steps: list[dict],
    since: float,
    solved: bool,
    probe: dict | None,
    terminal: Callable[[], str] | None = None,
    answer: Callable[[], str | None] | None = None,
    touched: bool = False,
    viewed: set[int] | None = None,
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
                    flows = lab_bridge.all_flows()
                learner_made = bool(chk.get("source") or chk.get("held") or chk.get("edited"))
                done = any(
                    _flow_matches(chk, f, since) and (learner_made or int(f.get("id", -1)) in (viewed or set()))
                    for f in flows
                )
            elif kind == "foreground" and probe:
                done = touched and probe.get("foreground") == chk.get("package")
            elif kind == "frida":
                done = bool(re.search(r"PID\s+Name", term()))
            elif kind == "solved":
                done = solved
            elif kind == "ran":
                done = ran(str(chk.get("cmd") or ""), term())
            elif kind == "terminal":
                # output: regex over what the terminal printed (commands echo too).
                # answer: the learner's own seeded answer appeared, i.e. they
                # decoded / decrypted / extracted it in the terminal.
                text = term()
                done = bool(text) and (chk.get("output") is None or _rx(chk["output"], text))
                if chk.get("answer"):
                    a = ans()
                    done = done and bool(a) and a in text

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
