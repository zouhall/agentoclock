"""The managed block the agent reads at the start of each session: its text, install and uninstall."""
from __future__ import annotations

import os
from typing import Dict, List, Optional, Sequence, Tuple

from .record import BIG_SIZES, atomic_write, done_pairs

START, END = "<!-- agentoclock:start -->", "<!-- agentoclock:end -->"
ENC = {"encoding": "utf-8", "errors": "surrogateescape", "newline": ""}


def _num(x: float) -> str:
    s = f"{x:.1f}"
    return s[:-2] if s.endswith(".0") else s


def fmt_duration(minutes: float) -> str:
    """8 min, 1.9 h, 2.1 days. Elapsed time, so a day is 24 h here."""
    if round(minutes, 1) < 60:
        return f"{_num(minutes)} min"
    hours = minutes / 60
    if round(hours, 1) < 24:
        return f"{_num(hours)} h"
    days = _num(hours / 24)
    return f"{days} day" if days == "1" else f"{days} days"


def _jobs_line(record: dict, sizes, word: str) -> Optional[str]:
    took = sorted(p["took_min"] for p in done_pairs(record, sizes))
    if len(took) < 3:
        return None
    return f"- Jobs sized in {word} took {fmt_duration(took[0])} to {fmt_duration(took[-1])} ({len(took)} finished jobs)."


def render(record: dict) -> str:
    top, sub = record["speed"]["top"], record["speed"]["sub"]
    lines = [START, f"## Agent O'Clock: your record on this machine (updated {record['generated_at'][:10]})", ""]
    if top.get("turns"):
        lines.append(f"- A turn takes {fmt_duration(top['p50_min'])} at the median. "
                     f"90% finish in under {fmt_duration(top['p90_min'])}.")
    if (sub.get("turns") or 0) >= 20:
        lines.append(f"- A subagent run takes {fmt_duration(sub['p50_min'])} at the median. "
                     f"90% finish in under {fmt_duration(sub['p90_min'])}.")
    lines += [x for x in (_jobs_line(record, BIG_SIZES, "days"), _jobs_line(record, ("hours",), "hours")) if x]
    lines += [
        "",
        "You work at machine speed. Your sense of duration comes from people and runs high.",
        "Do not offer a duration unless asked. Describe work by what gets delivered, how we will know it is done, "
        "and what you are waiting on.",
        "If asked how long, answer from this record and say when it is thin.",
        "Before you cut or defer something because it looks big, try the part that looks big.",
        END,
    ]
    return "\n".join(lines)


def read(path: str) -> str:
    if not os.path.exists(path):
        return ""
    with open(path, **ENC) as f:
        return f.read()


def find(content: str) -> Optional[Tuple[int, int]]:
    """(start, end) of the managed block, end just past the end marker."""
    i = content.find(START)
    j = content.find(END, i) if i >= 0 else -1
    return (i, j + len(END)) if i >= 0 and j >= 0 else None


def with_block(content: str, block: str) -> Tuple[str, str]:
    """(new content, action). Replaces a block in place, else appends one."""
    at = find(content)
    if at:
        new = content[:at[0]] + block + content[at[1]:]
        return new, ("unchanged" if new == content else "replaced")
    if not content:
        return block + "\n", "created"
    return content + "\n" + block + "\n", "appended"


def without_block(content: str) -> Tuple[str, bool]:
    """Undo with_block: drop the block, the newline after it and the one install put before it."""
    at = find(content)
    if not at:
        return content, False
    before, after = content[:at[0]], content[at[1]:]
    if after.startswith("\r\n"):
        after = after[2:]
    elif after.startswith("\n"):
        after = after[1:]
    if before.endswith("\n"):
        before = before[:-1]
    return before + after, True


def install(path: str, block: str, dry_run: bool = False) -> str:
    new, action = with_block(read(path), block)
    if action != "unchanged" and not dry_run:
        atomic_write(path, new)
    return action


def uninstall(path: str, dry_run: bool = False) -> bool:
    new, removed = without_block(read(path))
    if removed and not dry_run:
        atomic_write(path, new)
    return removed


def has_block(path: str) -> bool:
    return find(read(path)) is not None


def default_targets(roots: Dict[str, Sequence[str]]) -> List[str]:
    """One instruction file per agent folder that the scan reads, without files that are links to each other."""
    names = {"claude_code": "CLAUDE.md", "codex": "AGENTS.md"}
    seen, out = set(), []
    for agent, name in names.items():
        for root in roots.get(agent, ()):
            path = os.path.join(root, name)
            real = os.path.realpath(path)
            if real not in seen:
                seen.add(real)
                out.append(path)
    return out
