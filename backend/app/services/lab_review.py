"""A review of how the learner worked in a lab session: what they ran, what
failed and why, and coaching on technique.

Built from the session's terminal transcript (lab_bridge.terminal_text) and the
lab's guided steps. Rule-based and deterministic: the same session always gets
the same review, and nothing leaves the backend.
"""

from __future__ import annotations

import re
from collections import Counter

from app.services.lab_steps import _FAILED, _PROMPT

# Why a command failed, from its output, and what to do about it.
_ERRORS: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"not found or was not readable|No such file|cannot access|failed to stat", re.I),
     "file or path not found", "Check the path with `ls` (Tab completes names) before using it."),
    (re.compile(r"command not found", re.I),
     "unknown command", "Check the spelling; `which <tool>` shows whether a tool is installed."),
    (re.compile(r"Permission denied", re.I),
     "permission denied", "App sandboxes need root: use `adb shell su -c '...'` or run `adb root` first."),
    (re.compile(r"no devices/emulators found|device offline|device '.*' not found", re.I),
     "device not reachable", "`adb devices` shows whether the phone is connected."),
    (re.compile(r"Failed to spawn|unable to find process|Failed to attach", re.I),
     "frida could not reach the app", "Spawn with `frida -U -f <package>` or check the package name with `frida-ps -Ua`."),
    (re.compile(r"Exception in thread|Traceback \(most recent call last\)", re.I),
     "the tool crashed", "Read the last line of the error: it usually names the bad argument or file."),
    (re.compile(r"^error:|^Error:|INSTALL_FAILED", re.I | re.M),
     "the tool reported an error", "Read the error line; it says what the tool expected."),
]


def _blocks(transcript: str) -> list[tuple[str, str]]:
    """(command, its output) for everything the learner ran, in order."""
    marks = list(_PROMPT.finditer(transcript))
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(transcript)
        cmd = m.group(1).strip()
        if cmd:
            out.append((cmd, transcript[m.end():end].strip("\n")))
    return out


def _why(output: str) -> tuple[str, str] | None:
    if not _FAILED.search(output) and not re.search(r"INSTALL_FAILED|Failed to spawn|unable to find process", output):
        return None
    for rx, reason, tip in _ERRORS:
        if rx.search(output):
            return reason, tip
    return "the command failed", "Read the error output before trying again."


def _tool(cmd: str) -> str:
    words = cmd.split()
    if not words:
        return ""
    if words[0] in ("adb", "frida") and len(words) > 1 and not words[1].startswith("-"):
        return f"{words[0]} {words[1]}"
    return words[0]


def review(transcript: str, steps: list[dict], hints_used: int = 0) -> dict:
    blocks = _blocks(transcript)
    commands = []
    for cmd, output in blocks:
        why = _why(output)
        lines = [ln for ln in output.splitlines() if ln.strip()]
        commands.append({
            "cmd": cmd,
            "ok": why is None,
            "reason": why[0] if why else None,
            "error": next((ln.strip()[:200] for ln in lines if _FAILED.search(ln) or "error" in ln.lower()), None) if why else None,
            "output_lines": len(lines),
        })

    total = len(commands)
    failed = [c for c in commands if not c["ok"]]
    done = sum(1 for s in steps if s.get("done"))
    guided = sum(1 for s in steps if s.get("cmd")) or len(steps)
    feedback: list[dict] = []

    def good(text: str) -> None:
        feedback.append({"kind": "good", "text": text})

    def tip(text: str) -> None:
        feedback.append({"kind": "tip", "text": text})

    if total == 0:
        tip("No commands in this lab session yet. Work in the terminal and this review fills in as you go.")
        return {"commands": [], "summary": _summary(0, 0, done, len(steps), hints_used), "verdict": None, "feedback": feedback}

    # efficiency against the guided path
    ratio = total / max(guided, 1)
    if done == len(steps) and ratio <= 1.6 and len(failed) <= 1:
        good(f"Efficient: every step done in {total} commands, close to the guided path ({guided}).")
    elif ratio > 3:
        tip(f"{total} commands for a path that needs about {guided}. Plan each step before typing: what output do you expect?")

    # failures, and repeating them
    if not failed:
        good("No failed commands: you checked paths and names before using them.")
    else:
        reasons = Counter(c["reason"] for c in failed)
        top, n = reasons.most_common(1)[0]
        hint = next(t for rx, r, t in _ERRORS if r == top) if any(r == top for _, r, _ in _ERRORS) else "Read the error output before retrying."
        tip(f"{len(failed)} command(s) failed, most often: {top} ({n}x). {hint}")
    repeated = [c for c, k in Counter(c["cmd"] for c in failed).items() if k >= 2]
    if repeated:
        tip(f"`{repeated[0][:80]}` failed more than once. Re-running a failing command unchanged gives the same error: change one thing, then retry.")

    cmds = [c["cmd"] for c in commands]
    tools = Counter(_tool(c) for c in cmds)

    # technique coaching
    if any(re.search(r"\badb logcat\b", c) and not re.search(r"\s-s\b|\|\s*(grep|head|tail)\b|--pid|-e\s", c) for c in cmds):
        tip("You dumped the whole log. Filter it: `adb logcat -d -s <TAG>` for one tag, `--pid=$(adb shell pidof -s <pkg>)` for one app, or pipe to `grep`.")
    elif any(re.search(r"\badb logcat\b.*(\s-s\b|--pid)", c) for c in cmds):
        good("You filtered the system log by tag or process instead of reading all of it.")
    if any(re.search(r"\badb logcat\b(?!.*\s-d\b)(?!.*\|)", c) for c in cmds):
        tip("`adb logcat` without `-d` keeps streaming; add `-d` to dump and return to the prompt.")
    shell_one_offs = sum(1 for c in cmds if re.match(r"adb shell \S", c))
    if shell_one_offs >= 6:
        tip(f"{shell_one_offs} separate `adb shell <cmd>` calls. For a run of device commands, open one `adb shell` and work inside it.")
    if tools.get("jadx", 0) >= 2:
        tip("jadx ran more than once. Decompile once into a folder (`jadx -d src app.apk`) and search it with `grep -rn`.")
    if tools.get("apktool", 0) >= 3:
        tip("apktool ran several times. Decode once with `-o <dir>` and reuse the folder; rebuild only after editing.")
    if any(re.search(r"\bgrep\b", c) for c in cmds) and any(re.search(r"\bgrep\s+-[a-z]*r", c) for c in cmds):
        good("You searched recursively with grep instead of opening files one by one.")
    if any(re.match(r"frida\s.*-U\b", c) and not re.search(r"\s-f\s", c) for c in cmds) and any(
        re.search(r"\bfrida\b", (s.get("cmd") or "")) for s in steps
    ):
        tip("Checks that run at startup need the hook in place first: spawn with `frida -U -f <package> -l script.js` rather than attaching.")
    if any(re.search(r"base64\s+(-d|--decode)", c) for c in cmds):
        good("You decoded in the terminal, so the step that needed it is on record.")
    if any(re.search(r"\|\s*(head|tail|less)\b", c) for c in cmds):
        good("You trimmed long output (head/tail/less) instead of scrolling through it.")
    big = [c for c in commands if c["output_lines"] > 400]
    if big:
        tip(f"`{big[0]['cmd'][:60]}` printed {big[0]['output_lines']} lines. Narrow it with grep or head before reading.")
    if hints_used:
        tip(f"You used {hints_used} hint tier(s). Next time, write down what you expect each command to show; it makes the next step obvious sooner.")

    score = 100 - min(40, len(failed) * 8) - (15 if ratio > 3 else 0) - hints_used * 5
    verdict = "efficient" if score >= 85 else "good" if score >= 65 else "needs work"
    return {"commands": commands, "summary": _summary(total, len(failed), done, len(steps), hints_used), "verdict": verdict, "feedback": feedback}


def _summary(total: int, failed: int, done: int, steps: int, hints: int) -> dict:
    return {"commands": total, "failed": failed, "steps_done": done, "steps_total": steps, "hints_used": hints}
