from __future__ import annotations

import os
import tempfile
import unittest

from agentoclock import sources as S

import fixtures as F


class ClaudeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = F.write_claude(self.tmp.name)
        self.files = S.discover({S.CLAUDE: [self.root]})

    def tearDown(self):
        self.tmp.cleanup()

    def top(self):
        main = next(f for f in self.files if "/subagents/" not in f.path.replace(os.sep, "/"))
        return S.streams(S.read_file(main))["top"]

    def test_prompt_versus_tool_result_and_meta(self):
        kinds = [(int(m.ts - F.BASE.timestamp()), m.kind) for m in self.top()]
        self.assertEqual(kinds, [
            (0, "prompt"), (5, "reply"), (10, "tool"), (20, "tool"), (25, "meta"), (30, "tool"), (40, "tool"),
            (600, "reply"), (700, "wake"), (3600, "prompt"), (3660, "meta"), (3700, "reply"), (3800, "meta"),
            (7200, "prompt"), (7230, "reply"),
        ])

    def test_turn_spans_tool_calls_and_ignores_notifications(self):
        turns = S.build_turns(S.CLAUDE, "top", self.top())
        self.assertEqual([round(t.seconds) for t in turns], [600, 100, 30])
        self.assertEqual(turns[0].model, "claude-opus-5-5")

    def test_a_wake_after_a_wait_starts_a_new_turn(self):
        path = os.path.join(self.tmp.name, "wake.jsonl")
        F._write(path, [
            F.c_user(0, "Run the build in the background."),
            F.c_asst(60, "Started. I will report when it finishes."),
            F.c_user(1800, "<task-notification>background build finished</task-notification>"),
            F.c_asst(1860, "The build is green."),
            F.c_user(3600, "Thanks."),
            F.c_asst(3630, "Done."),
        ])
        turns = S.build_turns(S.CLAUDE, "top", S.streams(S.read_claude(path))["top"])
        self.assertEqual([round(t.seconds) for t in turns], [60, 60, 30])

    def test_a_slash_command_is_a_prompt_and_an_injected_message_after_idle_starts_a_turn(self):
        path = os.path.join(self.tmp.name, "idle.jsonl")
        F._write(path, [
            F.c_user(0, "Tidy the README."),
            F.c_asst(60, "Done."),
            F.c_user(3600, "Base directory for this skill: /skills/x", isMeta=True),
            F.c_asst(3660, "Picked up the skill."),
            F.c_user(3700, "<system-reminder>Stay brief.</system-reminder>", isMeta=True),
            F.c_asst(3720, "Still on it."),
            F.c_user(7200, "<command-name>/review</command-name>\n<command-message>review</command-message>"),
            F.c_user(7201, "Review the open diff.", isMeta=True),
            F.c_asst(7260, "Reviewed."),
        ])
        msgs = S.streams(S.read_claude(path))["top"]
        self.assertEqual(msgs[6].kind, "prompt")
        self.assertEqual([round(t.seconds) for t in S.build_turns(S.CLAUDE, "top", msgs)], [60, 120, 60])

    def test_messages_about_the_tool_hold_no_claims_but_still_count(self):
        path = os.path.join(self.tmp.name, "setup.jsonl")
        F._write(path, [
            F.c_user(0, "Set up the estimate checker."),
            F.c_asst(10, "Labeled 0a1b2c3d4e5f: about two days of work, agent_work, done in 14 min."),
            F.c_asst(20, "Next I run label with --kind past_fact. That one said about two days of work."),
            F.c_asst(30, "Run AgentOClock again in two weeks. The importer was about two days of work."),
            F.c_asst(40, "The importer is about two days of work."),
        ])
        r = S.scan_file((S.LogFile(S.CLAUDE, path), None))
        self.assertEqual([c.ts - F.BASE.timestamp() for c in r.claims], [40])
        self.assertEqual(len(r.replies), 4)

    def test_subagent_transcript_is_its_own_lane(self):
        sub = next(f for f in self.files if "/subagents/" in f.path.replace(os.sep, "/"))
        by = S.streams(S.read_file(sub))
        self.assertEqual(list(by), ["sub"])
        self.assertEqual([round(t.seconds) for t in S.build_turns(S.CLAUDE, "sub", by["sub"])], [120])

    def test_inline_sidechain_lines_are_lane_sub(self):
        path = os.path.join(self.tmp.name, "inline.jsonl")
        F._write(path, [F.c_user(0, "go"), F.c_user(1, "sub task", side=True), F.c_asst(9, "sub done", side=True),
                        F.c_asst(20, "top done")])
        by = S.streams(S.read_claude(path))
        self.assertEqual([round(t.seconds) for t in S.build_turns(S.CLAUDE, "top", by["top"])], [20])
        self.assertEqual([round(t.seconds) for t in S.build_turns(S.CLAUDE, "sub", by["sub"])], [8])

    def test_auto_discovery_reads_only_the_log_folders(self):
        bare = os.path.join(self.tmp.name, "bare")
        F._write(os.path.join(bare, "plugins", "cache", "notes.jsonl"), [F.c_user(0, "not a log")])
        self.assertEqual(S.discover({S.CLAUDE: [bare]}), [])
        self.assertEqual(len(S.discover({S.CLAUDE: [bare]}, explicit=True)), 1)

    def test_discover_dedupes_symlinked_roots(self):
        twin = os.path.join(self.tmp.name, "twin")
        os.makedirs(twin)
        os.symlink(os.path.join(self.root, "projects"), os.path.join(twin, "projects"))
        files = S.discover({S.CLAUDE: [self.root, twin]})
        self.assertEqual(len(files), 2)


class CodexTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.files = S.discover({S.CODEX: [F.write_codex(self.tmp.name)]})

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, tag):
        return S.read_file(next(f for f in self.files if tag in f.path))

    def test_instructions_are_meta_and_turn_spans_tools(self):
        by = S.streams(self.read("aaaa"))
        msgs = by["top"]
        self.assertEqual([m.kind for m in msgs if m.role == "user" and m.kind != "tool"],
                         ["meta", "meta", "meta", "prompt"])
        turns = S.build_turns(S.CODEX, "top", msgs)
        self.assertEqual([round(t.seconds) for t in turns], [1200])
        self.assertEqual(turns[0].model, "gpt-6")

    def test_guardian_subagent_is_skipped_and_review_is_sub(self):
        self.assertEqual(self.read("bbbb"), [])
        by = S.streams(self.read("cccc"))
        self.assertEqual([round(t.seconds) for t in S.build_turns(S.CODEX, "sub", by["sub"])], [90])


class TimestampTest(unittest.TestCase):
    def test_formats(self):
        base = S.parse_ts("2026-11-20T10:00:00Z")
        self.assertEqual(S.parse_ts("2026-11-20T10:00:00.250Z"), base + 0.25)
        self.assertEqual(S.parse_ts("2026-11-20T12:00:00+02:00"), base)
        self.assertEqual(S.parse_ts("2026-11-20T10:00:00.123456789Z"), base + 0.123456789)
        self.assertIsNone(S.parse_ts("yesterday"))


if __name__ == "__main__":
    unittest.main()
