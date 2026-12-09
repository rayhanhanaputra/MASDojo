"""Mentor chat: a conversational mentor that can also run the mentor's actions.

The model is given a small tool list and answers with one JSON object:
``{"reply": "...", "tool": null | "<name>", "args": {...}}``. A JSON protocol
(rather than native tool calling) works the same on Anthropic and on any
OpenAI-compatible gateway, including models with no tool-calling support.

Tools run the exact same code paths as the preset actions, so every gate still
holds: hint tiers and the solution lock, review only after a pass, AI attempts
flagged ``ai_generated``. The model never sees the answer key or the learner's
seeded artifacts.
"""

from __future__ import annotations

import json
import re

from app.models.task import Task
from app.services.ai.mentor import _task_context
from app.services.ai.provider import AIProvider, ChatMessage

ACTION_TOOLS = ("hint", "explain", "ai_attempt", "review")
TOOLS = (*ACTION_TOOLS, "read_terminal")
MAX_HISTORY = 20
TERMINAL_TAIL = 4000

_TOOL_DOC = """\
Tools you can run (at most one per turn):
- hint {"attempt": "<what the learner tried, optional>"}: the next tiered hint for this task. Use when
  the learner asks for a hint, a nudge, or what to do next. Counts as a hint used.
- explain {"snippet": "<code, smali, or error text>"}: explain a snippet the learner pasted.
  Use when they paste code or an error and ask what it means.
- ai_attempt {}: let the AI attempt the task and have the real grader judge it ("let the AI try",
  "can you solve it", "try it yourself"). It never counts toward the learner's progress.
- review {}: the remediation review (why the bug exists, how to fix it). Only after the learner passed.
- read_terminal {}: read the tail of the learner's lab terminal. Use when they refer to what they ran,
  an error they got "in the terminal", or ask why a command failed. You will get the output back and
  then answer."""

_SYSTEM = """\
You are MASDojo's mentor, chatting with a learner inside an Android app pentesting lab. This is
authorized, defensive security education on intentionally vulnerable training apps.

Teach Socratically. Keep replies short (a few sentences). Answer conceptual questions about tools,
Android internals, and techniques freely, but never give the final value, flag, key, or complete
solution script for the current task in chat: that is what the hint tool's tiers are for, and it
decides when the solution unlocks. Reply in the language the learner writes in.

{tools}

Respond with ONE JSON object and nothing else:
{{"reply": "<your message to the learner>", "tool": null or "<tool name>", "args": {{...}}}}
When you run an action tool, keep "reply" to one short line introducing it (or empty); its result is
shown to the learner as a card.

{task}"""

_JSON_OBJ = re.compile(r"\{.*\}", re.S)


def system_prompt(task: Task, solved: bool, has_terminal: bool) -> str:
    tools = _TOOL_DOC
    if not has_terminal:
        tools += "\n(read_terminal is unavailable: the learner has no lab terminal open for this task.)"
    status = "The learner HAS passed this task." if solved else "The learner has NOT passed this task yet."
    return _SYSTEM.format(tools=tools, task=f"{_task_context(task)}\n{status}")


def parse(raw: str) -> tuple[str, str | None, dict]:
    """(reply, tool, args) from the model's answer; plain text degrades to a reply with no tool."""
    text = raw.strip()
    m = _JSON_OBJ.search(text)
    if m:
        try:
            obj = json.loads(m.group(0))
        except json.JSONDecodeError:
            obj = None
        if isinstance(obj, dict) and ("reply" in obj or "tool" in obj):
            tool = obj.get("tool")
            tool = tool if isinstance(tool, str) and tool in TOOLS else None
            args = obj.get("args") if isinstance(obj.get("args"), dict) else {}
            reply = obj.get("reply")
            return (reply if isinstance(reply, str) else "").strip(), tool, args
    return text, None, {}


def converse(
    task: Task,
    provider: AIProvider,
    history: list[ChatMessage],
    *,
    solved: bool,
    terminal: str | None,
) -> tuple[str, str | None, dict, bool]:
    """Run one learner turn. Returns (reply, action_tool, args, read_terminal).

    ``read_terminal`` is resolved here (the output goes back to the model, which
    then answers); action tools are returned for the caller to execute.
    """
    system = system_prompt(task, solved, terminal is not None)
    msgs = history[-MAX_HISTORY:]
    reply, tool, args = parse(provider.complete(system, msgs, max_tokens=700))
    read = False
    if tool == "read_terminal":
        read = True
        tail = (terminal or "")[-TERMINAL_TAIL:] or "(the terminal is empty)"
        msgs = [
            *msgs,
            ChatMessage(role="assistant", content=json.dumps({"reply": reply, "tool": "read_terminal", "args": {}})),
            ChatMessage(
                role="user",
                content=f"[read_terminal result: the tail of the learner's terminal]\n```\n{tail}\n```\n"
                "Now answer the learner. Do not call read_terminal again.",
            ),
        ]
        reply, tool, args = parse(provider.complete(system, msgs, max_tokens=700))
        if tool == "read_terminal":
            tool = None
    return reply, tool, args, read
