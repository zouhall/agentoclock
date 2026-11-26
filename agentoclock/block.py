"""The managed block the agent reads at the start of each session: its text, install and uninstall."""
from __future__ import annotations

import os
import re
from typing import Dict, List, Optional, Sequence, Tuple

from .record import BIG_SIZES, atomic_write, done_pairs
from .sources import CLAUDE, CODEX, log_dirs

START, END = "<!-- agentoclock:start -->", "<!-- agentoclock:end -->"
ENC = {"encoding": "utf-8", "errors": "surrogateescape", "newline": ""}


def _num(x: float) -> str:
    s = f"{x:.1f}"
    return s[:-2] if s.endswith(".0") else s


def fmt_duration(minutes: float) -> str:
    """8 min, 1.9 h, 50.6 h, 6 days. Hours run up to 100, so elapsed days are not mixed up with a job sized in days."""
    if round(minutes, 1) < 60:
        return f"{_num(minutes)} min"
    hours = minutes / 60
    if round(hours, 1) < 100:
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


class BlockError(ValueError):
    """The file has markers that do not form exactly one block. Nothing may be written to it."""


FENCE = re.compile(r" {0,3}(`{3,}|~{3,})")
BOM = "\ufeff"


def _closes(line: str, fence: str) -> bool:
    m = FENCE.match(line)
    return bool(m) and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line[m.end():].strip()


def _fenced(lines: List[str]) -> List[bool]:
    """Which lines sit inside a ``` or ~~~ code fence, fence lines included. A fence that never closes is plain
    text, so that a block appended after it still counts."""
    inside, i = [False] * len(lines), 0
    while i < len(lines):
        m = FENCE.match(lines[i])
        close = next((j for j in range(i + 1, len(lines)) if _closes(lines[j], m.group(1))), None) if m else None
        if close is None:
            i += 1
            continue
        inside[i:close + 1] = [True] * (close + 1 - i)
        i = close + 1
    return inside


def find(content: str) -> Optional[Tuple[int, int]]:
    """(start, end) of the managed block, end just past the end marker. None when the file has no marker.

    A marker counts only when it is alone on its line, outside a code fence. A byte order mark that an editor put
    before line one is not part of the line. Any other mix of markers raises BlockError, because guessing where the
    block ends could delete the person's own lines.
    """
    lines = content.split("\n")
    bodies = [line[:-1] if line.endswith("\r") else line for line in lines]
    bom = len(BOM) if bodies[0].startswith(BOM) else 0
    bodies[0] = bodies[0][bom:]
    starts, ends, pos = [], [], bom
    for line, body, fenced in zip(lines, bodies, _fenced(bodies)):
        if body == START and not fenced:
            starts.append(pos)
        elif body == END and not fenced:
            ends.append(pos + len(END))
        pos += len(line) + 1 - bom
        bom = 0
    if not starts and not ends:
        return None
    if len(starts) != 1 or len(ends) != 1 or ends[0] < starts[0]:
        raise BlockError(f"{len(starts)} start and {len(ends)} end markers, expected one of each with the start first")
    return starts[0], ends[0]


def with_block(content: str, block: str) -> Tuple[str, str]:
    """(new content, action). Replaces a block in place, else appends one."""
    at = find(content)
    if at:
        new = content[:at[0]] + block + content[at[1]:]
        return new, ("unchanged" if new == content else "replaced")
    if not content:
        return block + "\n", "created"
    return content + "\n" + block + "\n", "appended"


def _ends_in_blank_line(text: str) -> bool:
    lines = text.split("\n")
    return len(lines) >= 2 and lines[-1] == "" and lines[-2].rstrip("\r") == ""


def without_block(content: str) -> Tuple[str, bool]:
    """Undo with_block: drop the block and the line break after it.

    The line break before the block goes too when the block ends the file (with_block put it there) or when a blank
    line precedes it. Otherwise it ends the person's own line, and dropping it would merge two lines.
    """
    at = find(content)
    if not at:
        return content, False
    before, after = content[:at[0]], content[at[1]:]
    for nl in ("\r\n", "\n"):
        if after.startswith(nl):
            after = after[len(nl):]
            break
    if not after or _ends_in_blank_line(before):
        before = before[:-2] if before.endswith("\r\n") else before[:-1] if before.endswith("\n") else before
    return before + after, True


def install(path: str, block: str, dry_run: bool = False) -> str:
    """Write the block into path. Raises BlockError, before writing, when the file's markers are broken.

    The action is "created" only when no file was there before.
    """
    new, action = with_block(read(path), block)
    if action == "created" and os.path.lexists(path):
        action = "appended"
    if action != "unchanged" and not dry_run:
        atomic_write(path, new)
    return action


def uninstall(path: str, dry_run: bool = False) -> bool:
    """Remove the block from path. Raises BlockError, before writing, when the file's markers are broken."""
    new, removed = without_block(read(path))
    if removed and not dry_run:
        atomic_write(path, new)
    return removed


def has_block(path: str) -> bool:
    return find(read(path)) is not None


def default_targets(roots: Dict[str, Sequence[str]]) -> List[str]:
    """One instruction file per agent folder whose logs the scan reads, without files that are links to each other.

    A folder that only matches the name, such as a router's config folder or an old copy with no log folder, gets none.
    """
    names = {CLAUDE: "CLAUDE.md", CODEX: "AGENTS.md"}
    seen, out = set(), []
    for agent, name in names.items():
        for root in roots.get(agent, ()):
            if not log_dirs(agent, root, explicit=False):
                continue
            path = os.path.join(root, name)
            real = os.path.realpath(path)
            if real not in seen:
                seen.add(real)
                out.append(path)
    return out
