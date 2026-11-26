"""Find Claude Code and Codex logs and read them into Message and Turn.

Read-only. Nothing here writes a file or opens a socket.
"""
from __future__ import annotations

import calendar
import glob
import hashlib
import json
import os
import re
import stat
from datetime import datetime, timezone
from typing import Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple

from . import claims as claims_mod

CLAUDE, CODEX = "claude_code", "codex"
TOP, SUB = "top", "sub"


class Message(NamedTuple):
    ts: float
    role: str  # "user" | "assistant"
    kind: str  # "prompt" | "wake" | "reply" | "tool" | "meta"
    text: str
    model: Optional[str]
    locator: str  # "<path>#<line>"


class Turn(NamedTuple):
    agent: str
    lane: str
    start_ts: float
    end_ts: float
    model: Optional[str]

    @property
    def seconds(self) -> float:
        return self.end_ts - self.start_ts


class LogFile(NamedTuple):
    agent: str
    path: str


def split_locator(locator: str) -> Tuple[str, int]:
    path, _, line = locator.rpartition("#")
    return path, int(line)


# --- discovery -------------------------------------------------------------

def _roots(env: str, default: str, prefix: str) -> List[str]:
    home = os.path.expanduser("~")
    roots = [os.environ[env]] if os.environ.get(env) else []
    roots.append(os.path.join(home, default))
    roots += sorted(glob.glob(os.path.join(home, prefix + "-*")))
    return [r for r in roots if os.path.isdir(r)]


def default_roots() -> Dict[str, List[str]]:
    return {CLAUDE: _roots("CLAUDE_CONFIG_DIR", ".claude", ".claude"),
            CODEX: _roots("CODEX_HOME", ".codex", ".codex")}


def log_dirs(agent: str, root: str, explicit: bool) -> List[str]:
    subs = ("projects",) if agent == CLAUDE else ("sessions", "archived_sessions")
    found = [os.path.join(root, s) for s in subs if os.path.isdir(os.path.join(root, s))]
    return found or ([root] if explicit else [])


def _size(path: str) -> Optional[int]:
    """Size of a regular file, or None when it is not one or is gone by now."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_size if stat.S_ISREG(st.st_mode) else None


def discover(roots: Dict[str, Sequence[str]], explicit: bool = False) -> List[LogFile]:
    """Every .jsonl log under the roots, deduped by real path, largest first.

    An auto-discovered root is read only in its log folders. A root the person named (explicit) with no log folder
    is read whole.
    """
    seen, sized = set(), []
    for agent in (CLAUDE, CODEX):
        for root in roots.get(agent, ()):
            for d in log_dirs(agent, root, explicit):
                for p in glob.glob(os.path.join(d, "**", "*.jsonl"), recursive=True):
                    real = os.path.realpath(p)
                    size = None if real in seen else _size(real)
                    if size is None:
                        continue
                    seen.add(real)
                    sized.append((size, LogFile(agent, real)))
    sized.sort(key=lambda x: (-x[0], x[1].path))
    return [f for _, f in sized]


# --- timestamps -------------------------------------------------------------

TS = re.compile(r"(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d):(\d\d)(?:\.(\d+))?(Z|[+-]\d\d:?\d\d)?")


def parse_ts(s: Optional[str]) -> Optional[float]:
    if not s:
        return None
    m = TS.match(s)
    if not m:
        return None
    y, mo, d, h, mi, sec = (int(m.group(i)) for i in range(1, 7))
    t = calendar.timegm((y, mo, d, h, mi, sec, 0, 0, 0))
    if m.group(7):
        t += float("0." + m.group(7))
    tz = m.group(8)
    if tz and tz != "Z":
        sign = 1 if tz[0] == "+" else -1
        hh, mm = int(tz[1:3]), int(tz[-2:])
        t -= sign * (hh * 3600 + mm * 60)
    return float(t)


# --- what counts as a prompt -------------------------------------------------

META_PREFIXES = (
    "<task-notification", "<system-reminder", "<command-", "<local-command", "<bash-", "<user-prompt-submit-hook",
    "Caveat:", "[Request interrupted", "# AGENTS.md instructions", "<environment_context", "<user_instructions",
    "This session is being continued from a previous conversation",
)
TAG_WRAPPED = re.compile(r"<([A-Za-z][\w-]*)\b[^>]*>.*</\1>", re.S)


def is_meta_text(text: str) -> bool:
    s = text.strip()
    return s.startswith(META_PREFIXES) or bool(TAG_WRAPPED.fullmatch(s))


# --- Claude Code ------------------------------------------------------------

def _claude_text(content) -> Tuple[str, bool, bool]:
    """(text, has_tool_result, has_image) of a message content field."""
    if isinstance(content, str):
        return content, False, False
    texts, tool, image = [], False, False
    for b in content or ():
        if not isinstance(b, dict):
            continue
        t = b.get("type")
        if t == "text":
            texts.append(b.get("text") or "")
        elif t == "tool_result":
            tool = True
        elif t == "image":
            image = True
    return "\n".join(texts), tool, image


# Claude Code writes API errors, usage-limit notices and "no response requested" as assistant lines from this model.
SYNTHETIC = "<synthetic>"
# A finished background task or delegate re-invokes the agent. The wait before it is not agent work, so it starts a new turn.
WAKE_PREFIX = "<task-notification"


def read_claude(path: str) -> List[Tuple[str, Message]]:
    """(lane, Message) for every user and assistant line. Sidechain lines and subagent files are lane sub."""
    sub_file = "/subagents/" in path.replace(os.sep, "/")
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for n, line in enumerate(f, 1):
            if '"type":"assistant"' not in line and '"type":"user"' not in line:
                continue
            if '"api-request' in line[:400]:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            kind = d.get("type") if isinstance(d, dict) else None
            if kind not in ("user", "assistant"):
                continue
            ts = parse_ts(d.get("timestamp"))
            if ts is None:
                continue
            lane = SUB if sub_file or d.get("isSidechain") else TOP
            m = d.get("message") or {}
            text, tool, image = _claude_text(m.get("content"))
            loc = f"{path}#{n}"
            if kind == "assistant":
                model = m.get("model") or None
                if d.get("isApiErrorMessage") or model == SYNTHETIC:
                    out.append((lane, Message(ts, "assistant", "meta", text, None, loc)))
                else:
                    out.append((lane, Message(ts, "assistant", "reply" if text.strip() else "tool", text, model, loc)))
                continue
            origin = d.get("origin")
            head = text.lstrip()
            if tool:
                k = "tool"
            elif head.startswith(WAKE_PREFIX):
                k = "wake"
            elif head.startswith("<command-") and "<command-name>" in head:
                k = "prompt"  # the echo of a slash command the person typed
            elif (d.get("isMeta") or d.get("isCompactSummary") or d.get("isVisibleInTranscriptOnly")
                  or (isinstance(origin, dict) and origin.get("kind") not in (None, "human"))):
                k = "meta"
            elif text.strip():
                k = "meta" if is_meta_text(text) else "prompt"
            else:
                k = "prompt" if image else "meta"
            out.append((lane, Message(ts, "user", k, text, None, loc)))
    return out


# --- Codex ------------------------------------------------------------------

CODEX_HEAD = re.compile(r'\{"timestamp":"([^"]+)","type":"response_item","payload":\{"type":"(\w+)"')
CODEX_SKIP = {"additional_tools", "configuration_update"}
# Codex's guardian subagent approves each tool call in a second or two. It is not work the person asked for.
CODEX_SKIP_SUBAGENTS = {"guardian"}


def _codex_subagent(src) -> Optional[str]:
    """The subagent kind of a Codex session_meta source, or None for a top-level session."""
    if not isinstance(src, dict) or "subagent" not in src:
        return None
    kind = src["subagent"]
    if isinstance(kind, dict):
        kind = kind.get("other") or next(iter(kind), "other")
    return str(kind)


def read_codex(path: str) -> List[Tuple[str, Message]]:
    lane, model, out = TOP, None, []
    with open(path, encoding="utf-8", errors="replace") as f:
        for n, line in enumerate(f, 1):
            head = line[:240]
            if '"type":"session_meta"' in head:
                try:
                    src = (json.loads(line).get("payload") or {}).get("source")
                except ValueError:
                    src = None
                kind = _codex_subagent(src)
                if kind in CODEX_SKIP_SUBAGENTS:
                    return []
                if kind is not None:
                    lane = SUB
                continue
            if '"type":"turn_context"' in head:
                mm = re.search(r'"model":"([^"]+)"', line)
                model = mm.group(1) if mm else model
                continue
            if '"type":"response_item"' not in head:
                continue
            loc = f"{path}#{n}"
            fast = CODEX_HEAD.match(line)
            if fast and fast.group(2) != "message":  # tool lines can be megabytes; skip the JSON parse
                ts, ptype, p = parse_ts(fast.group(1)), fast.group(2), {}
            else:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                p = d.get("payload") or {}
                ts, ptype = parse_ts(d.get("timestamp")), p.get("type")
            if ts is None or not ptype or ptype in CODEX_SKIP:
                continue
            if ptype != "message":
                role = "user" if ptype.endswith("_output") else "assistant"
                out.append((lane, Message(ts, role, "tool", "", model if role == "assistant" else None, loc)))
                continue
            role = p.get("role")
            text = "\n".join(b.get("text") or "" for b in (p.get("content") or ()) if isinstance(b, dict))
            if role == "assistant":
                out.append((lane, Message(ts, "assistant", "reply" if text.strip() else "tool", text, model, loc)))
            elif role == "user":
                k = "prompt" if text.strip() and not is_meta_text(text) else "meta"
                out.append((lane, Message(ts, "user", k, text, None, loc)))
            else:
                out.append((lane, Message(ts, "user", "meta", text, None, loc)))
    return out


def read_file(lf: LogFile) -> List[Tuple[str, Message]]:
    return read_claude(lf.path) if lf.agent == CLAUDE else read_codex(lf.path)


def streams(rows: Iterable[Tuple[str, Message]]) -> Dict[str, List[Message]]:
    """Messages per lane, in time order (file order breaks ties)."""
    by: Dict[str, List[Message]] = {}
    for lane, m in rows:
        by.setdefault(lane, []).append(m)
    for msgs in by.values():
        msgs.sort(key=lambda m: m.ts)
    return by


# --- turns ------------------------------------------------------------------

AGENT_KINDS = ("reply", "tool")
TURN_STARTS = ("prompt", "wake")
# A skill expansion, hook output or other injected message that arrives after this much idle time woke the agent.
IDLE_SPLIT_S = 300


def turn_spans(msgs: Sequence[Message]) -> List[Tuple[int, int]]:
    """(start index, last agent event index) for each turn that has an agent event.

    A prompt or a wake starts a turn. So does any other user message, tool results aside, that comes more than
    IDLE_SPLIT_S after the turn's last agent event, because the wait before it is not agent work.
    """
    spans, start, last = [], None, None
    for i, m in enumerate(msgs):
        woke = m.role == "user" and m.kind == "meta" and last is not None and m.ts - msgs[last].ts > IDLE_SPLIT_S
        if m.kind in TURN_STARTS or woke:
            if start is not None and last is not None:
                spans.append((start, last))
            start, last = i, None
        elif m.kind in AGENT_KINDS and start is not None:
            last = i
    if start is not None and last is not None:
        spans.append((start, last))
    return spans


def build_turns(agent: str, lane: str, msgs: Sequence[Message]) -> List[Turn]:
    out = []
    for s, e in turn_spans(msgs):
        model = next((m.model for m in reversed(msgs[s:e + 1]) if m.model), None)
        out.append(Turn(agent, lane, msgs[s].ts, msgs[e].ts, model))
    return out


# --- one file, both passes --------------------------------------------------

class FileResult(NamedTuple):
    agent: str
    path: str
    replies: List[Tuple[float, str]]  # (ts, message_key) of each agent reply
    turns: List[Turn]
    claims: List[claims_mod.Claim]
    first: Optional[float]
    last: Optional[float]
    error: Optional[str]


def message_key(agent: str, m: Message) -> str:
    """A message's identity in any file. Forks and copies of a log repeat a message under another path and line."""
    return hashlib.sha1(f"{agent}\x00{m.ts!r}\x00{m.text}".encode("utf-8", "surrogatepass")).hexdigest()


TOOL_TALK = re.compile(r"agentoclock|agent_work|--kind", re.I)


def claims_in(agent: str, m: Message, key: str) -> List[claims_mod.Claim]:
    """The claims in one agent message. A message about this tool, such as the setup session's "Labeled ...: about two
    days of work, agent_work" lines, holds none, or it would feed the before-and-after rate it measures."""
    if TOOL_TALK.search(m.text):
        return []
    out = []
    for h in claims_mod.find_claims(m.text):
        out.append(claims_mod.Claim(
            id=claims_mod.claim_id(key, h.pos), ts=m.ts,
            date=datetime.fromtimestamp(m.ts, timezone.utc).strftime("%Y-%m-%d"), agent=agent, model=m.model,
            phrase=h.phrase, said_h_lo=h.lo_h, said_h_hi=h.hi_h, size=claims_mod.size_of(h.lo_h), rules=h.rules,
            locator=m.locator))
    return out


def scan_file(job: Tuple[LogFile, Optional[float]]) -> FileResult:
    lf, since = job
    try:
        return _scan(lf, since)
    except Exception as ex:  # a line in a shape no reader expects costs its file, not the whole scan
        return FileResult(lf.agent, lf.path, [], [], [], None, None, f"{type(ex).__name__}: {ex}")


def _scan(lf: LogFile, since: Optional[float]) -> FileResult:
    by = streams(read_file(lf))
    replies, turns, found, seen = [], [], [], []
    for lane, msgs in by.items():
        turns += [t for t in build_turns(lf.agent, lane, msgs) if since is None or t.start_ts >= since]
        for m in msgs:
            if since is not None and m.ts < since:
                continue
            if m.kind in ("prompt", "reply"):
                seen.append(m.ts)
            if m.kind == "reply":
                key = message_key(lf.agent, m)
                replies.append((m.ts, key))
                found += claims_in(lf.agent, m, key)
    return FileResult(lf.agent, lf.path, replies, turns, found, min(seen, default=None), max(seen, default=None), None)


class Merged(NamedTuple):
    files: Dict[str, int]  # per agent
    agent_messages: Dict[str, int]  # per agent
    reply_ts: List[float]  # sorted
    turns: List[Turn]
    claims: List[claims_mod.Claim]
    first: Optional[float]
    last: Optional[float]
    errors: List[str]


def merge(results: Iterable[FileResult]) -> Merged:
    """All files as one scan. A reply, turn or claim that several files hold, as forks and copies do, counts once,
    and a claim keeps the locator of the first such file by path."""
    files: Dict[str, int] = {}
    replies: Dict[str, Tuple[str, float]] = {}
    turns: Dict[Tuple[str, str, float, float], Turn] = {}
    claims: Dict[str, claims_mod.Claim] = {}
    firsts, lasts, errors = [], [], []
    for r in sorted(results, key=lambda r: r.path):
        files[r.agent] = files.get(r.agent, 0) + 1
        for ts, key in r.replies:
            replies.setdefault(key, (r.agent, ts))
        for t in r.turns:
            turns.setdefault((t.agent, t.lane, t.start_ts, t.end_ts), t)
        for c in r.claims:
            claims.setdefault(c.id, c)
        firsts += [r.first] if r.first is not None else []
        lasts += [r.last] if r.last is not None else []
        errors += [r.error] if r.error else []
    per_agent: Dict[str, int] = {}
    for agent, _ in replies.values():
        per_agent[agent] = per_agent.get(agent, 0) + 1
    return Merged(files, per_agent, sorted(ts for _, ts in replies.values()), list(turns.values()), list(claims.values()),
                  min(firsts, default=None), max(lasts, default=None), errors)
