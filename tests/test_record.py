from __future__ import annotations

import unittest

from agentoclock import record
from agentoclock.claims import Claim

CLAIM = Claim("a1b2c3d4", 0.0, "2026-11-08", "claude_code", "claude-opus-5-5", "1-day", 8.0, 16.0, "days", ["job"], "f#3")


class PairTest(unittest.TestCase):
    def test_done_pair(self):
        p = record.make_pair(CLAIM, "agent_work", "done", asked=False, took_min=10.0)
        self.assertEqual(list(p), ["id", "date", "agent", "model", "phrase", "size", "said_h_lo", "said_h_hi",
                                   "kind", "outcome", "asked", "took_min", "ratio", "verdict"])
        self.assertEqual((p["took_min"], p["ratio"], p["verdict"]), (10.0, 48.0, "early"))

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


if __name__ == "__main__":
    unittest.main()
