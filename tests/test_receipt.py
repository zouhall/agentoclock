from __future__ import annotations

import json
import os
import struct
import tempfile
import unittest

from agentoclock import receipt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def png_size(path):
    with open(path, "rb") as f:
        data = f.read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", data[16:24])


class ReceiptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        with open(os.path.join(ROOT, "data", "example-record.json")) as f:
            self.record = json.load(f)

    def tearDown(self):
        self.tmp.cleanup()

    def test_text_leads_with_pairs_when_there_are_enough(self):
        text = receipt.render_text(self.record)
        self.assertIn("16 of 22 jobs finished", text)
        self.assertIn("4 inside the estimate. 2 late.", text)
        self.assertIn("50 of 65", text)

    def test_text_leads_with_speed_when_no_claim_is_labeled(self):
        record = dict(self.record, pairs=[])
        text = receipt.render_text(record)
        self.assertIn("Half of my agent's turns", text)
        self.assertNotIn("THE AGENT SAID", text)
        self.assertIn("5,327 turns", text)
        self.assertIn("36         day-size claims not checked yet", text)

    def test_labels_without_finished_jobs_still_show_up(self):
        quote = {"id": "q1", "size": "days", "kind": "offer_copy", "outcome": None, "asked": False}
        text = receipt.render_text(dict(self.record, pairs=[quote, dict(quote, id="q2")]))
        self.assertIn("2 claims checked. 0 were agent work, 0 finished.", text)
        self.assertIn("34         day-size claims not checked yet", text)

    def test_png_is_written_for_a_full_and_an_empty_record(self):
        full = os.path.join(self.tmp.name, "full.png")
        empty = os.path.join(self.tmp.name, "empty.png")
        receipt.render_png(self.record, full)
        receipt.render_png({"schema": 1}, empty)
        self.assertEqual(png_size(full)[0], 1200)
        self.assertEqual(png_size(empty)[0], 1200)
        self.assertGreater(png_size(full)[1], png_size(empty)[1])

    def test_durations_read_like_a_person_wrote_them(self):
        self.assertEqual(receipt.fmt_minutes(1.4), "1.4 min")
        self.assertEqual(receipt.fmt_minutes(29.2), "29 min")
        self.assertEqual(receipt.fmt_minutes(234), "3.9 h")
        self.assertEqual(receipt.fmt_minutes(3 * 1440), "3 days")
        self.assertEqual(receipt.fmt_ratio(48.98), "49×")
        self.assertEqual(receipt.fmt_ratio(0.37), "0.4×")


if __name__ == "__main__":
    unittest.main()
