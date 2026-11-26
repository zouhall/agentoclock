from __future__ import annotations

import unittest

from agentoclock.casefile import Case, estimate_excerpt, redact
from agentoclock.claims import find_claims
from agentoclock.sources import Message

import fixtures as F


class RedactTest(unittest.TestCase):
    def test_every_key_shape_is_masked(self):
        for name, key in F.FAKE_KEYS.items():
            with self.subTest(name=name):
                out = redact(f"use {key} now")
                secret = key.split("=")[-1].split(" ")[-1]
                self.assertNotIn(secret, out)
                self.assertIn("[redacted]", out)
                self.assertTrue(out.startswith("use "))

    def test_secret_pairs_keep_the_name(self):
        self.assertEqual(redact('api_key: "abc123"'), "api_key: [redacted]")
        self.assertEqual(redact("DB_PASSWORD=swordfish"), "DB_PASSWORD=[redacted]")

    def test_plain_text_and_paths_without_digits_survive(self):
        text = "This is about two days of work in /home/someone/projects/agentoclock/agentoclock."
        self.assertEqual(redact(text), text)

    def test_excerpt_redacts_before_cutting_and_marks_the_phrase(self):
        key = F.FAKE_KEYS["anthropic"]
        text = "x" * 290 + key + " That is about two days of work. " + key + "y" * 400
        (hit,) = find_claims(text)
        msg = Message(0.0, "assistant", "reply", text, None, "f#1")
        case = Case(None, "top", msg, hit, None, None, [])
        out = estimate_excerpt(case)
        self.assertIn("⟦two days⟧", out)
        self.assertNotIn("Zq9Zq9", out)
        self.assertLess(len(out), 700)


class PrivateDetailTest(unittest.TestCase):
    def test_emails_and_ip_addresses_are_masked(self):
        mail = "sam" + "@" + "example.org"
        self.assertEqual(redact(f"mail {mail} from 10.0.0.12 now"), "mail [redacted] from [redacted] now")


if __name__ == "__main__":
    unittest.main()
