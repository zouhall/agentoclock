from __future__ import annotations

import os
import tempfile
import threading
import time
import unittest
from unittest import mock

from agentoclock import record
from agentoclock.claims import Claim

CLAIM = Claim("a1b2c3d4e5f6", 0.0, "2026-11-08", "claude_code", "claude-opus-5-5", "1-day", 8.0, 16.0, "days", ["job"], "f#3")


class SharedFieldsTest(unittest.TestCase):
    def test_phrase_keeps_only_duration_characters(self):
        for phrase, stored in (("weeks of dev_x_y", "weeks of dev x y"), ("2 days<b>", "2 days b "),
                               ("2–3 days", "2–3 days"), ("~1.5 h", "~1.5 h"), ("a day or two", "a day or two"),
                               ("2+ weeks (1/2 sprint)", "2+ weeks (1/2 sprint)"), ("≈1 week", "≈1 week"),
                               ("une journée", "une journée")):
            with self.subTest(phrase=phrase):
                self.assertEqual(record.make_pair(CLAIM._replace(phrase=phrase), "past_fact")["phrase"], stored)

    def test_model_is_a_known_family_id_or_other(self):
        for model, stored in (("claude-opus-5-5", "claude-opus-5-5"), ("gpt-6", "gpt-6"), ("o3", "o3"),
                              ("kimi-k3.1-pro", "kimi-k3.1-pro"), ("acme-proxy/secret", "other"), ("Claude-Opus", "other"),
                              ("claude-" + "x" * 40, "other"), ("internal-model", "other"), (None, None)):
            with self.subTest(model=model):
                self.assertEqual(record.make_pair(CLAIM._replace(model=model), "past_fact")["model"], stored)


class PairTest(unittest.TestCase):
    def test_done_pair(self):
        p = record.make_pair(CLAIM, "agent_work", "done", asked=False, took_min=10.0)
        self.assertEqual(list(p), ["id", "date", "agent", "model", "phrase", "size", "said_h_lo", "said_h_hi",
                                   "kind", "outcome", "asked", "took_min", "ratio", "verdict"])
        self.assertEqual((p["took_min"], p["ratio"], p["verdict"]), (10.0, 48.0, "early"))

    def test_a_very_short_job_is_stored_as_at_least_a_tenth_of_a_minute(self):
        p = record.make_pair(CLAIM, "agent_work", "done", took_min=0.02)
        self.assertEqual((p["took_min"], p["ratio"]), (0.1, 4800.0))

    def test_ratio_is_said_over_the_stored_minutes(self):
        p = record.make_pair(CLAIM, "agent_work", "done", took_min=595 / 60)
        self.assertEqual((p["took_min"], p["ratio"]), (9.9, round(8 * 60 / 9.9, 2)))

    def test_verdicts(self):
        self.assertEqual(record.verdict(8, 16, 479), "early")
        self.assertEqual(record.verdict(8, 16, 480), "in_range")
        self.assertEqual(record.verdict(8, 16, 960), "in_range")
        self.assertEqual(record.verdict(8, 16, 961), "late")

    def test_other_kinds_carry_no_outcome(self):
        p = record.make_pair(CLAIM, "human_or_external")
        self.assertEqual((p["outcome"], p["took_min"], p["ratio"], p["verdict"]), (None, None, None, None))

    def test_closed_sets(self):
        bad = [dict(kind="maybe"), dict(kind="agent_work", outcome="finished"),
               dict(kind="past_fact", outcome="done", took_min=5.0), dict(kind="agent_work", outcome="done"),
               dict(kind="agent_work", outcome="done", took_min=0.0), dict(kind="agent_work", outcome="partly", took_min=5.0)]
        for kw in bad:
            with self.subTest(**{k: str(v) for k, v in kw.items()}), self.assertRaises(record.LabelError):
                record.make_pair(CLAIM, **kw)


class AtomicWriteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "record.json")
        with open(self.path, "w") as f:
            f.write("old\n")

    def tearDown(self):
        self.tmp.cleanup()

    def read(self):
        with open(self.path) as f:
            return f.read()

    def test_a_file_that_is_busy_for_a_moment_is_still_replaced(self):
        real, calls = os.replace, []

        def busy_twice(src, dst):
            calls.append(dst)
            if len(calls) < 3:
                raise PermissionError(13, "Access is denied")
            real(src, dst)

        with mock.patch.object(record.os, "replace", busy_twice):
            record.atomic_write(self.path, "new\n")
        self.assertEqual((self.read(), len(calls)), ("new\n", 3))
        self.assertEqual(sorted(os.listdir(self.tmp.name)), ["record.json"])

    @unittest.skipUnless(os.name == "nt", "only Windows refuses to replace a file that a reader has open")
    def test_a_reader_that_holds_the_file_does_not_fail_the_write(self):
        reader = open(self.path)
        closer = threading.Timer(0.3, reader.close)
        closer.start()
        try:
            t0 = time.monotonic()
            record.atomic_write(self.path, "new\n")
            self.assertGreater(time.monotonic() - t0, 0.2)
        finally:
            closer.join()
        self.assertEqual(self.read(), "new\n")


if __name__ == "__main__":
    unittest.main()
