"""Hand-written synthetic logs in the Claude Code JSONL and Codex rollout shapes.

Fake secrets are assembled at run time so no key-shaped string sits in the repo.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

BASE = datetime(2026, 11, 20, 10, 0, 0, tzinfo=timezone.utc)
SESSION = "11111111-2222-3333-4444-555555555555"
PROJECT = "-home-demo-widget-shop"
PROMPT_1 = "Add a CSV export to the reports page of the widget shop."

FAKE_KEYS = {
    "anthropic": "sk-ant-" + "api03-" + "Zq9" * 12,
    "openai": "sk-" + "proj-" + "Ab3" * 10,
    "github": "gh" + "p_" + "Xy7" * 12,
    "github_pat": "github" + "_pat_" + "11AB" * 8,
    "aws": "AK" + "IA" + "QWERTYUIOPASDFGH",
    "slack": "xo" + "xb-" + "1234567890-abcdefghij",
    "bearer": "Bearer " + "tok" + "en.abc123.def456",
    "hex": "deadbeef" * 5,
    "pem": "-----BEGIN " + "PRIVATE KEY-----\nMIIEv" + "QIBADANBg\n-----END " + "PRIVATE KEY-----",
    "password": "password" + "=" + "hunter2hunter2",
}


def at(sec: float) -> str:
    return (BASE + timedelta(seconds=sec)).strftime("%Y-%m-%dT%H:%M:%S.") + f"{int(sec * 1000) % 1000:03d}Z"


def _write(path: str, rows) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(r if isinstance(r, str) else json.dumps(r, separators=(",", ":")))
            f.write("\n")
    return path


# --- Claude Code ------------------------------------------------------------

def c_user(sec, content, side=False, **extra):
    return {"parentUuid": None, "isSidechain": side, "type": "user", "message": {"role": "user", "content": content},
            "uuid": f"u-{sec}", "timestamp": at(sec), **extra}


def c_asst(sec, text=None, tool=False, side=False, model="claude-opus-5-5", **extra):
    content = []
    if text is not None:
        content.append({"type": "text", "text": text})
    if tool:
        content.append({"type": "tool_use", "id": f"t{sec}", "name": "Bash", "input": {"command": "make test"}})
    return {"parentUuid": None, "isSidechain": side, "type": "assistant",
            "message": {"role": "assistant", "model": model, "content": content}, "uuid": f"a-{sec}",
            "timestamp": at(sec), **extra}


def c_result(sec, side=False):
    return c_user(sec, [{"type": "tool_result", "tool_use_id": f"t{sec}", "content": "ok"}], side=side)


def claude_session_rows():
    k = FAKE_KEYS
    return [
        {"type": "api-request", "body": {"messages": [{"type": "user"}]}, "timestamp": at(0)},
        c_user(0, PROMPT_1),
        c_asst(5, "Plan: this is about two days of work for the export and its tests. Starting now."),
        c_asst(10, tool=True),
        c_result(20),
        c_user(25, "<system-reminder>Remember the style guide.</system-reminder>", isMeta=True),
        c_asst(30, tool=True),
        c_result(40),
        c_asst(600, "Export done. All 12 tests pass."),
        c_user(700, "<task-notification>background build finished</task-notification>"),
        '{"type":"user","message":{"content":"truncated',
        c_user(3600, f"Thanks. Deploy with {k['anthropic']} and {k['github']} please, {k['password']}"),
        c_asst(3660, "API Error: overloaded", model="<synthetic>", isApiErrorMessage=True),
        c_asst(3700, f"Deployed. I used {k['bearer']} as told."),
        c_user(3800, [{"type": "text", "text": "[Request interrupted by user]"}]),
        c_user(7200, "Last thing: estimate the admin rewrite."),
        c_asst(7230, "Effort: 3 weeks for the admin rewrite, if a person did it."),
    ]


def claude_subagent_rows():
    return [
        c_user(30, "Find every call site of export_csv.", side=True),
        c_asst(40, tool=True, side=True),
        c_result(50, side=True),
        c_asst(150, "Found 3 call sites.", side=True),
    ]


def write_claude(root: str) -> str:
    """A Claude Code config folder with one session and one subagent transcript. Returns the folder."""
    proj = os.path.join(root, "projects", PROJECT)
    _write(os.path.join(proj, SESSION + ".jsonl"), claude_session_rows())
    _write(os.path.join(proj, SESSION, "subagents", "agent-a1.jsonl"), claude_subagent_rows())
    return root


# --- Codex ------------------------------------------------------------------

def x_line(sec, typ, payload):
    return {"timestamp": at(sec), "type": typ, "payload": payload}


def x_msg(sec, role, text):
    kind = "output_text" if role == "assistant" else "input_text"
    return x_line(sec, "response_item", {"type": "message", "role": role, "content": [{"type": kind, "text": text}]})


def codex_rows(source="vscode", start=86400):
    s = start
    return [
        x_line(s - 5, "session_meta", {"id": "abc", "source": source, "originator": "codex_cli"}),
        x_line(s - 4, "turn_context", {"model": "gpt-6", "cwd": "/w"}),
        x_msg(s - 3, "user", "<environment_context>\n<cwd>/w</cwd>\n</environment_context>"),
        x_msg(s - 2, "user", "# AGENTS.md instructions for /w\n\nBe brief."),
        x_msg(s - 1, "developer", "You are Codex."),
        x_msg(s + 0, "user", "Port the parser to Rust."),
        x_line(s + 2, "response_item", {"type": "reasoning", "summary": []}),
        x_line(s + 3, "response_item", {"type": "function_call", "name": "shell", "arguments": "{}"}),
        x_line(s + 60, "response_item", {"type": "function_call_output", "output": "ok"}),
        x_msg(s + 61, "assistant", "Realistically this is a 3-day job, but I will start now."),
        x_line(s + 62, "event_msg", {"type": "token_count"}),
        x_msg(s + 1200, "assistant", "Done, the port compiles and the tests pass."),
    ]


def write_codex(root: str) -> str:
    day = os.path.join(root, "sessions", "2026", "11", "21")
    _write(os.path.join(day, "rollout-2026-11-21T10-00-00-aaaa.jsonl"), codex_rows())
    _write(os.path.join(day, "rollout-2026-11-21T11-00-00-bbbb.jsonl"),
           codex_rows(source={"subagent": {"other": "guardian"}}, start=90000))
    _write(os.path.join(day, "rollout-2026-11-21T12-00-00-cccc.jsonl"), [
        x_line(95000, "session_meta", {"id": "rev", "source": {"subagent": "review"}}),
        x_msg(95001, "user", "Review the diff."),
        x_msg(95091, "assistant", "Two nits, no bugs."),
    ])
    return root


def write_all(root: str):
    """(claude dir, codex dir) under root."""
    return write_claude(os.path.join(root, "claude")), write_codex(os.path.join(root, "codex"))
