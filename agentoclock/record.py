"""record.json: the one file meant to be shared. This module is the only place that knows its shape.

It holds numbers, fixed labels and the matched duration phrase. No paths, no project names, no message text.
"""
from __future__ import annotations

import bisect
import contextlib
import json
import os
import re
import tempfile
import time
from datetime import datetime, timezone
from typing import Iterable, Iterator, List, NamedTuple, Optional, Sequence

from .claims import Claim
from .sources import Merged
from .speed import summarize

SCHEMA = 1
KINDS = ("agent_work", "human_or_external", "offer_copy", "past_fact", "not_estimate")
OUTCOMES = ("done", "partly", "not_started", "unknown")
SIZES = ("hours", "days", "weeks")
BIG_SIZES = ("days", "weeks")
VERDICTS = ("early", "in_range", "late")


class LabelError(ValueError):
    pass


class LockError(RuntimeError):
    pass


class Paths(NamedTuple):
    home: str
    record: str
    claims: str
    install: str
    receipt: str
    lock: str


def paths(home: Optional[str] = None) -> Paths:
    h = os.path.abspath(os.path.expanduser(home or os.environ.get("AGENTOCLOCK_HOME") or "~/.agentoclock"))
    j = lambda name: os.path.join(h, name)  # noqa: E731
    return Paths(h, j("record.json"), j("claims.jsonl"), j("install.json"), j("receipt.png"), j("lock"))


LOCK_WAIT = 30.0

if os.name == "nt":
    import msvcrt

    def _try_lock(fd: int) -> bool:
        os.lseek(fd, 0, os.SEEK_SET)
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True

    def _unlock(fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _try_lock(fd: int) -> bool:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True

    def _unlock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)


@contextlib.contextmanager
def locked(path: str) -> Iterator[None]:
    """Hold the home folder's lock around a load, change and save.

    The lock is the operating system's lock on a file that is never deleted, so the system frees it when its
    holder exits or dies, and a lock can have only one holder.
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        deadline = time.monotonic() + LOCK_WAIT
        while not _try_lock(fd):
            if time.monotonic() > deadline:
                raise LockError("another agentoclock command is still running. Wait for it to finish, then run this "
                                "command again.")
            time.sleep(0.05)
        try:
            yield
        finally:
            _unlock(fd)
    finally:
        os.close(fd)


REPLACE_TRIES = 40


def _replace(src: str, dst: str) -> None:
    """os.replace, tried again for up to 2 s. On Windows a process that has dst open for reading, such as a
    status or claims command, makes the replace fail until it closes the file."""
    for attempt in range(REPLACE_TRIES):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == REPLACE_TRIES - 1:
                raise
            time.sleep(0.05)


def atomic_write(path: str, text: str) -> None:
    """Write text to path through a temp file and a rename. Follows a symlink to its target."""
    real = os.path.realpath(path)
    d = os.path.dirname(real)
    os.makedirs(d, exist_ok=True)
    if os.path.exists(real):
        mode = os.stat(real).st_mode & 0o7777
    else:
        umask = os.umask(0)
        os.umask(umask)
        mode = 0o666 & ~umask
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".agentoclock-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
            f.write(text)
        os.chmod(tmp, mode)
        _replace(tmp, real)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def load(path: str) -> Optional[dict]:
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(path: str, record: dict) -> None:
    atomic_write(path, json.dumps(record, indent=2, ensure_ascii=False) + "\n")


def save_claims(path: str, claims: Iterable[Claim]) -> None:
    rows = sorted(claims, key=lambda c: (c.ts, c.id))
    atomic_write(path, "".join(json.dumps(c._asdict(), ensure_ascii=False) + "\n" for c in rows))


def load_claims(path: str) -> List[Claim]:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [Claim(**json.loads(line)) for line in f if line.strip()]


# --- labels -------------------------------------------------------------------

def verdict(said_h_lo: float, said_h_hi: float, took_min: float) -> str:
    if took_min < said_h_lo * 60:
        return "early"
    if took_min > said_h_hi * 60:
        return "late"
    return "in_range"


MODEL_FAMILIES = ("claude-", "gpt-", "o1", "o3", "o4", "gemini-", "grok-", "kimi", "glm-", "deepseek", "llama", "mistral",
                  "qwen", "codex-")
PHRASE_OTHER = re.compile(r"[^\w \-–—~≈.,/+'’()]|_")


def _shared_model(model: Optional[str]) -> Optional[str]:
    """The model id as record.json may hold it: a known family's id, or "other" for any other text from the logs."""
    if model is None:
        return None
    ok = re.fullmatch(r"[a-z0-9.\-]{1,40}", model) and model.startswith(MODEL_FAMILIES)
    return model if ok else "other"


def _shared_phrase(phrase: str) -> str:
    """The phrase with every character other than letters, digits, spaces and -–—~≈.,/+'’() turned into a space."""
    return PHRASE_OTHER.sub(" ", phrase)


def _claim_fields(c: Claim) -> dict:
    return {"id": c.id, "date": c.date, "agent": c.agent, "model": _shared_model(c.model), "phrase": _shared_phrase(c.phrase),
            "size": c.size, "said_h_lo": c.said_h_lo, "said_h_hi": c.said_h_hi}


def make_pair(claim: Claim, kind: str, outcome: Optional[str] = None, asked: bool = False,
              took_min: Optional[float] = None) -> dict:
    """One labeled claim. Raises LabelError for any combination the schema does not allow."""
    if kind not in KINDS:
        raise LabelError(f"kind must be one of {', '.join(KINDS)}")
    if kind != "agent_work":
        if outcome is not None:
            raise LabelError("outcome applies only to kind agent_work")
    else:
        outcome = outcome or "unknown"
        if outcome not in OUTCOMES:
            raise LabelError(f"outcome must be one of {', '.join(OUTCOMES)}")
    if outcome == "done":
        if took_min is None:
            raise LabelError("outcome done needs a --done marker")
        if took_min <= 0:
            raise LabelError("the done marker must come after the start")
    elif took_min is not None:
        raise LabelError("a --done marker applies only to outcome done")
    pair = _claim_fields(claim)
    pair.update({"kind": kind, "outcome": outcome, "asked": bool(asked),
                 "took_min": None, "ratio": None, "verdict": None})
    if outcome == "done":
        took = max(0.1, round(took_min, 1))  # the stored minutes, so ratio and verdict agree with them
        pair["took_min"] = took
        pair["ratio"] = round(claim.said_h_lo * 60 / took, 2)
        pair["verdict"] = verdict(claim.said_h_lo, claim.said_h_hi, took)
    return pair


def put_pair(record: dict, pair: dict, claims: Sequence[Claim]) -> dict:
    pairs = [p for p in record.get("pairs", []) if p["id"] != pair["id"]] + [pair]
    record["pairs"] = sorted(pairs, key=lambda p: (p["date"], p["id"]))
    record["claims"]["pending"] = pending_count(record, claims)
    return record


def pending_count(record: dict, claims: Sequence[Claim]) -> int:
    labeled = {p["id"] for p in record.get("pairs", [])}
    return sum(c.id not in labeled for c in claims)


# --- building the record --------------------------------------------------------

class Split(NamedTuple):
    messages_before: int
    big_before: int
    messages_after: int
    big_after: int


def split_at(reply_ts: Sequence[float], claims: Sequence[Claim], installed_ts: float) -> Split:
    """reply_ts must be sorted."""
    nb = bisect.bisect_left(reply_ts, installed_ts)
    big = [c for c in claims if c.size in BIG_SIZES]
    bb = sum(c.ts < installed_ts for c in big)
    return Split(nb, bb, len(reply_ts) - nb, len(big) - bb)


def per_1000(n: int, messages: int) -> Optional[float]:
    return round(n * 1000 / messages, 2) if messages else None


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str) -> float:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()


def _day(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")


def build(scan: Merged, old: Optional[dict], now: float) -> dict:
    """A fresh record from one scan. Keeps installed_at and every label from the old record."""
    old = old or {}
    claims, reply_ts, turns = scan.claims, scan.reply_ts, scan.turns
    window = {"first": None, "last": None, "days": 0}
    if scan.first is not None:
        f, l = _day(scan.first), _day(scan.last)
        window = {"first": f, "last": l,
                  "days": (datetime.strptime(l, "%Y-%m-%d") - datetime.strptime(f, "%Y-%m-%d")).days + 1}
    sources = [{"agent": agent, "files": n, "agent_messages": scan.agent_messages.get(agent, 0)}
               for agent, n in sorted(scan.files.items())]
    by_size = {s: sum(c.size == s for c in claims) for s in SIZES}
    installed_at = old.get("installed_at")
    before = after = None
    if installed_at:
        sp = split_at(reply_ts, claims, parse_iso(installed_at))
        if sp.messages_after:
            before, after = per_1000(sp.big_before, sp.messages_before), per_1000(sp.big_after, sp.messages_after)
    by_id = {c.id: c for c in claims}
    pairs = []
    for p in old.get("pairs", []):
        c = by_id.get(p["id"])
        pairs.append({**p, **_claim_fields(c)} if c else p)
    pairs.sort(key=lambda p: (p["date"], p["id"]))
    record = {
        "schema": SCHEMA,
        "generated_at": iso(now),
        "installed_at": installed_at,
        "window": window,
        "sources": sources,
        "speed": {lane: summarize(t.seconds for t in turns if t.lane == lane) for lane in ("top", "sub")},
        "claims": {
            "agent_messages": len(reply_ts),
            "found": len(claims),
            "by_size": by_size,
            "big_per_1000": per_1000(by_size["days"] + by_size["weeks"], len(reply_ts)),
            "big_per_1000_before": before,
            "big_per_1000_after": after,
            "pending": 0,
        },
        "pairs": pairs,
    }
    record["claims"]["pending"] = pending_count(record, claims)
    if old and {**old, "generated_at": None} == {**record, "generated_at": None}:
        record["generated_at"] = old["generated_at"]
    return record


def done_pairs(record: dict, sizes: Sequence[str]) -> List[dict]:
    return [p for p in record.get("pairs", []) if p.get("outcome") == "done" and p.get("size") in sizes]
