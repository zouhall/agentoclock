"""agentoclock command line. One function per subcommand."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from multiprocessing import Pool
from typing import Dict, List, NamedTuple, Optional

from . import __version__, block, record
from .casefile import CaseError, load_case, marker_ts, render as render_case
from .claims import Claim
from .sources import CLAUDE, CODEX, Merged, default_roots, discover, merge, scan_file


class Fail(Exception):
    """A user-facing error. main() prints it and exits 1."""


# --- shared helpers -------------------------------------------------------------

def _paths(args) -> record.Paths:
    return record.paths(args.home)


def _roots(args):
    if args.claude_dir or args.codex_dir:
        return {CLAUDE: args.claude_dir or [], CODEX: args.codex_dir or []}
    return default_roots()


def _need_record(p: record.Paths) -> dict:
    rec = record.load(p.record)
    if rec is None:
        raise Fail(f"no record yet in {p.home}. Run: agentoclock scan")
    return rec


def _find_claim(p: record.Paths, cid: str) -> Claim:
    claims = record.load_claims(p.claims)
    hit = [c for c in claims if c.id == cid] or [c for c in claims if c.id.startswith(cid)]
    if len(hit) != 1:
        raise Fail(f"no claim {cid}" if not hit else f"{cid} matches {len(hit)} claims, give more of the id")
    return hit[0]


def _installed_files(p: record.Paths) -> List[str]:
    return (record.load(p.install) or {}).get("files", [])


def _created_files(p: record.Paths) -> List[str]:
    """Installed files that did not exist before install wrote them."""
    return (record.load(p.install) or {}).get("created", [])


def _set_installed_files(p: record.Paths, files: List[str], created: List[str]) -> None:
    files = sorted(set(files))
    record.atomic_write(p.install, json.dumps({"files": files, "created": sorted(set(created) & set(files))}, indent=2) + "\n")


def _check_markers(targets: List[str]) -> None:
    """Fail, naming each file, when any target's markers do not form one block. Runs before anything is written."""
    bad = []
    for t in targets:
        try:
            block.has_block(t)
        except block.BlockError as ex:
            bad.append(f"{t}: {ex}")
    if bad:
        raise Fail("these files have broken agentoclock markers, so nothing was written to them:\n  " + "\n  ".join(bad)
                   + "\nFix the markers by hand (one start line, then one end line, each alone on its line), then run again.")


def _live_files(p: record.Paths) -> List[str]:
    """Installed files that still hold the block. Fails when one of them has broken markers."""
    files = _installed_files(p)
    _check_markers(files)
    return [f for f in files if block.has_block(f)]


def _n(x) -> str:
    return "n/a" if x is None else f"{x:,}" if isinstance(x, int) else f"{x:g}"


def _changed_since(path: str, since: float) -> bool:
    try:
        return os.path.getmtime(path) >= since
    except OSError:
        return False  # gone since discover listed it


class ScanRun(NamedTuple):
    record: dict
    scan: Merged
    seconds: float


def _run_scan(args) -> ScanRun:
    t0 = time.time()
    p = _paths(args)
    files = discover(_roots(args), explicit=bool(args.claude_dir or args.codex_dir))
    since = time.time() - args.since * 86400 if args.since else None
    if since is not None:
        files = [f for f in files if _changed_since(f.path, since)]
    jobs = [(f, since) for f in files]
    workers = min(os.cpu_count() or 1, 8)
    if len(jobs) > 8 and workers > 1:
        with Pool(workers) as pool:
            results = list(pool.imap_unordered(scan_file, jobs, chunksize=2))
    else:
        results = [scan_file(j) for j in jobs]
    scan = merge(results)
    with record.locked(p.lock):
        rec = record.build(scan, record.load(p.record), time.time())
        record.save_claims(p.claims, scan.claims)
        record.save(p.record, rec)
    return ScanRun(rec, scan, time.time() - t0)


def _summary(run: ScanRun, p: record.Paths) -> str:
    rec = run.record
    w, s, c = rec["window"], rec["speed"], rec["claims"]
    files = sum(x["files"] for x in rec["sources"])
    per_agent = ", ".join(f"{x['agent']} {x['files']:,}" for x in rec["sources"]) or "none"
    out = [f"Read {files:,} log files ({per_agent}) in {run.seconds:.1f} s."]
    if w["first"]:
        out.append(f"{c['agent_messages']:,} agent messages from {w['first']} to {w['last']} ({w['days']} days).")
    for lane, name in (("top", "Turns"), ("sub", "Subagent runs")):
        x = s[lane]
        if x["turns"]:
            out.append(f"{name}: {x['turns']:,}. Median {block.fmt_duration(x['p50_min'])}, "
                       f"90% under {block.fmt_duration(x['p90_min'])}, 99% under {block.fmt_duration(x['p99_min'])}. "
                       f"Over an hour: {x['over_60_min_share'] * 100:.1f}%.")
        else:
            out.append(f"{name}: none found.")
    b = c["by_size"]
    out.append(f"Estimates found: {c['found']:,} (hours {b['hours']}, days {b['days']}, weeks {b['weeks']}). "
               f"Sized at 8 working hours or more: {_n(c['big_per_1000'])} per 1,000 agent messages.")
    out.append(f"Labeled {len(rec['pairs'])}, pending {c['pending']}.")
    if run.scan.errors:
        out.append(f"{len(run.scan.errors)} files could not be read.")
    out.append(f"Wrote {p.record}")
    return "\n".join(out)


# --- subcommands ------------------------------------------------------------------

def cmd_scan(args) -> int:
    p = _paths(args)
    run = _run_scan(args)
    print(json.dumps(run.record, indent=2) if args.json else _summary(run, p))
    return 0


def labeling_order(rows: List[Claim], now: float, labeled_messages=frozenset()) -> List[Claim]:
    """Order claims so that a small labeling budget covers many days.

    One claim per message comes first, with the days in rotation from the newest. A second claim from a message,
    or any claim from a message that already has a label, comes after those. Claims from the last 24 hours come
    last, because their outcome is not in the log yet.
    """
    seen_message, slot, keyed = set(labeled_messages), {}, []
    for c in sorted(rows, key=lambda c: (-c.ts, c.id)):
        repeat = c.locator in seen_message
        seen_message.add(c.locator)
        n = slot.get((repeat, c.date), 0)
        slot[(repeat, c.date)] = n + 1
        keyed.append(((c.ts > now - 86400, repeat, n, -c.ts, c.id), c))
    return [c for _, c in sorted(keyed, key=lambda x: x[0])]


def cmd_claims(args) -> int:
    p = _paths(args)
    rec = _need_record(p)
    kinds = {x["id"]: x["kind"] for x in rec.get("pairs", [])}
    claims = record.load_claims(p.claims)
    labeled_messages = set() if args.all else {c.locator for c in claims if c.id in kinds}
    rows = labeling_order([c for c in claims if args.all or c.id not in kinds], time.time(), labeled_messages)
    if not rows:
        print("No unlabeled claims." if not args.all else "No claims.")
        return 0
    for c in rows[:args.limit]:
        tag = f"  [{kinds[c.id]}]" if c.id in kinds else ""
        print(f"{c.id}  {c.date}  {c.size:<5}  {c.phrase}{tag}")
    if len(rows) > args.limit:
        print(f"({len(rows) - args.limit} more, --limit N shows more)")
    return 0


def cmd_case(args) -> int:
    p = _paths(args)
    claim = _find_claim(p, args.id)
    try:
        sys.stdout.write(render_case(load_case(claim), more=args.more))
    except CaseError as ex:
        raise Fail(str(ex))
    return 0


def cmd_label(args) -> int:
    p = _paths(args)
    _need_record(p)
    claim = _find_claim(p, args.id)
    took = None
    if args.start and not args.done:
        raise Fail("--start goes with --done")
    if args.done:
        if args.outcome != "done":
            raise Fail("a --done marker applies only to --outcome done")
        try:
            case = load_case(claim)
            start = marker_ts(case, args.start) if args.start else case.message.ts
            took = (marker_ts(case, args.done) - start) / 60
        except CaseError as ex:
            raise Fail(str(ex))
    try:
        pair = record.make_pair(claim, args.kind, args.outcome, args.asked == "yes", took)
    except record.LabelError as ex:
        raise Fail(str(ex))
    with record.locked(p.lock):
        rec = _need_record(p)
        record.put_pair(rec, pair, record.load_claims(p.claims))
        record.save(p.record, rec)
    msg = f"Labeled {claim.id}: {pair['kind']}"
    if pair["outcome"]:
        msg += f", {pair['outcome']}"
    if pair["took_min"] is not None:
        msg += f", took {block.fmt_duration(pair['took_min'])}, said {claim.phrase} ({pair['verdict']}, ratio {pair['ratio']:g})"
    print(msg + f". Pending {rec['claims']['pending']}.")
    return 0


def cmd_receipt(args) -> int:
    from . import receipt  # written separately; the rest of the CLI works without it

    p = _paths(args)
    rec = _need_record(p)
    out = os.path.abspath(os.path.expanduser(args.out or p.receipt))
    print(receipt.render_text(rec))
    receipt.render_png(rec, out)
    print(f"Receipt image: {out}")
    return 0


def cmd_card(args) -> int:
    print(block.render(_need_record(_paths(args))))
    return 0


def _install_into(p: record.Paths, rec: dict, targets: List[str], dry_run: bool) -> Dict[str, str]:
    """{real path: action} for each target."""
    text = block.render(rec)
    actions = {}
    for t in targets:
        action = block.install(t, text, dry_run=dry_run)
        link = f" (a link to {os.path.realpath(t)})" if os.path.islink(t) else ""
        print(f"{'would be ' if dry_run else ''}{action}: {t}{link}")
        actions[os.path.realpath(t)] = action
    return actions


def cmd_install(args) -> int:
    p = _paths(args)
    with record.locked(p.lock):
        return _install(p, args)


def _install(p: record.Paths, args) -> int:
    rec = _need_record(p)
    targets = [os.path.abspath(os.path.expanduser(f)) for f in (args.file or block.default_targets(default_roots()))]
    if not targets:
        raise Fail("no target found. Pass --file PATH.")
    _check_markers(targets)
    actions = _install_into(p, rec, targets, args.dry_run)
    if args.dry_run:
        return 0
    created = [f for f, a in actions.items() if a == "created"]
    _set_installed_files(p, _installed_files(p) + list(actions), _created_files(p) + created)
    if not rec.get("installed_at"):
        rec["installed_at"] = record.iso(time.time())
        record.save(p.record, rec)
        print(f"installed_at set to {rec['installed_at']}")
    return 0


def cmd_uninstall(args) -> int:
    p = _paths(args)
    with record.locked(p.lock):
        return _uninstall(p, args)


def _uninstall(p: record.Paths, args) -> int:
    if args.file:
        targets = [os.path.abspath(os.path.expanduser(f)) for f in args.file]
    else:
        targets = _installed_files(p)
        if not targets:
            defaults = block.default_targets(default_roots())
            _check_markers(defaults)
            targets = [t for t in defaults if block.has_block(t)]
    _check_markers(targets)
    if not targets:
        print("Nothing installed.")
        return 0
    created = _created_files(p)
    for t in targets:
        removed = block.uninstall(t, dry_run=args.dry_run)
        print(f"{'would remove' if args.dry_run else 'removed'}: {t}" if removed else f"no block: {t}")
        real = os.path.realpath(t)
        if removed and not args.dry_run and real in created and block.read(real) == "":
            os.remove(real)
            print(f"deleted: {t} (install created it, and it is empty now)")
    if not args.dry_run:
        gone = {os.path.realpath(t) for t in targets}
        left = [f for f in _installed_files(p) if f not in gone]
        _set_installed_files(p, left, created)
        rec = record.load(p.record)
        if rec and rec.get("installed_at") and not left:
            rec["installed_at"] = None
            record.save(p.record, rec)
            print("No file holds the block now, so installed_at is cleared.")
    return 0


def cmd_again(args) -> int:
    p = _paths(args)
    run = _run_scan(args)
    rec, c = run.record, run.record["claims"]
    print(_summary(run, p))
    print()
    if not rec.get("installed_at"):
        print("Not installed yet, so there is no before and after. Run agentoclock install first.")
        return 0
    sp = record.split_at(run.scan.reply_ts, run.scan.claims, record.parse_iso(rec["installed_at"]))
    print(f"Installed {rec['installed_at']}.")
    print(f"Before: {_n(c['big_per_1000_before'])} day-size estimates per 1,000 agent messages "
          f"({sp.big_before} in {sp.messages_before:,} messages).")
    print(f"After:  {_n(c['big_per_1000_after'])} day-size estimates per 1,000 agent messages "
          f"({sp.big_after} in {sp.messages_after:,} messages).")
    with record.locked(p.lock):
        live = _live_files(p)
        if live:
            print()
            _install_into(p, rec, live, dry_run=False)
    return 0


def cmd_status(args) -> int:
    p = _paths(args)
    roots = default_roots()
    files = discover(roots)
    for agent in (CLAUDE, CODEX):
        n = sum(f.agent == agent for f in files)
        print(f"{agent}: {n:,} log files under {', '.join(roots[agent]) or 'no folder found'}")
    print(f"Home: {p.home}")
    rec = record.load(p.record)
    if rec is None:
        print("No scan yet. Run: agentoclock scan")
        return 0
    c = rec["claims"]
    print(f"Last scan: {rec['generated_at']}. Claims found {c['found']:,}, labeled {len(rec['pairs'])}, pending {c['pending']}.")
    try:
        live = _live_files(p)
    except Fail as ex:
        print(ex)
        return 0
    if live:
        print(f"Installed {rec.get('installed_at')} in: {', '.join(live)}")
    else:
        print("Not installed.")
    return 0


# --- parser ---------------------------------------------------------------------------

def parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--home", help="where agentoclock keeps its files (default $AGENTOCLOCK_HOME or ~/.agentoclock)")
    logs = argparse.ArgumentParser(add_help=False)
    logs.add_argument("--claude-dir", action="append", help="Claude Code folder to read, repeatable (replaces auto-discovery)")
    logs.add_argument("--codex-dir", action="append", help="Codex folder to read, repeatable (replaces auto-discovery)")

    ap = argparse.ArgumentParser(prog="agentoclock", description="How fast your coding agent really works, from its own logs.")
    ap.add_argument("--version", action="version", version=f"agentoclock {__version__}")
    sub = ap.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    def add(name, fn, help_, parents=(common,)):
        sp = sub.add_parser(name, help=help_, parents=list(parents))
        sp.set_defaults(fn=fn)
        return sp

    sp = add("scan", cmd_scan, "read the logs and write record.json", (common, logs))
    sp.add_argument("--since", type=float, metavar="DAYS", help="only the last DAYS days")
    sp.add_argument("--json", action="store_true", help="print record.json instead of the summary")

    sp = add("claims", cmd_claims, "list unlabeled estimates, spread over days")
    sp.add_argument("--limit", type=int, default=20)
    sp.add_argument("--all", action="store_true", help="include labeled claims")

    sp = add("case", cmd_case, "show what is needed to judge one claim")
    sp.add_argument("id")
    sp.add_argument("--more", action="store_true", help="show every later message")

    sp = add("label", cmd_label, "store a label for one claim")
    sp.add_argument("id")
    sp.add_argument("--kind", required=True, choices=record.KINDS)
    sp.add_argument("--outcome", choices=record.OUTCOMES)
    sp.add_argument("--asked", choices=("yes", "no"), default="no")
    sp.add_argument("--start", metavar="mNN", help="marker where the work started (default: the claim)")
    sp.add_argument("--done", metavar="mNN", help="marker where the work was reported finished")

    sp = add("receipt", cmd_receipt, "print the receipt and write its image")
    sp.add_argument("--out", metavar="PATH")

    add("card", cmd_card, "print the managed block without writing it")

    sp = add("install", cmd_install, "write the managed block into the agent instruction files")
    sp.add_argument("--file", action="append", metavar="PATH")
    sp.add_argument("--dry-run", action="store_true")

    sp = add("uninstall", cmd_uninstall, "remove the managed block")
    sp.add_argument("--file", action="append", metavar="PATH")
    sp.add_argument("--dry-run", action="store_true")

    sp = add("again", cmd_again, "rescan and compare before and after the install", (common, logs))
    sp.set_defaults(since=None)

    add("status", cmd_status, "paths, counts and install state")
    return ap


def main(argv: Optional[List[str]] = None) -> int:
    # A Windows pipe defaults to the ANSI code page, which cannot encode the ⟦ ⟧ that case prints.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = parser().parse_args(argv)
    try:
        return args.fn(args)
    except (Fail, record.LockError) as ex:
        print(f"agentoclock: {ex}", file=sys.stderr)
        return 1
    except BrokenPipeError:
        return 0
