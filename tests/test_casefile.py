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


class ReviewLeakTest(unittest.TestCase):
    """Secret shapes the review found unmasked. Every fake secret is assembled here, at run time."""

    def test_each_shape_is_masked(self):
        pw = "Hunter" + "2" + "horse"
        tok = "aB3" * 7
        cases = {
            "url password": (f"postgres://admin:{pw}" + "@localhost:5432/app", pw),
            "DB_PASS": (f"DB_PASS={pw}", pw),
            "SMTP_PASS": (f"export SMTP_PASS='{pw}'", pw),
            "pw": (f"login with pw: {pw}", pw),
            "short key value": ("STRIPE_KEY=" + "zx" + "q", "zxq"),
            "camelCase key": ("const stripeKey = " + "zx" + "q;", "zxq"),
            "curl -u": (f"curl -u admin:{pw} https://example.org", pw),
            "curl --user": (f"curl --user admin:{pw} https://example.org", pw),
            "password is": (f"The password is {pw}.", pw),
            "token is": (f"Your token is {pw}", pw),
            "20-char token": (f"use {tok} now", tok),
            "sk- after _": ("id_" + "sk-" + "abcdefghijklmnop", "abcdefghijklmnop"),
            "Basic scheme": ("Authorization: Basic " + "dXNlcjpw" + "YXNz", "dXNlcjpw"),
            "Token scheme": ('curl -H "Authorization: Token ' + "qwe" + "rty" + '" https://x', "qwerty"),
        }
        for name, (text, secret) in cases.items():
            with self.subTest(name=name):
                out = redact(text)
                self.assertNotIn(secret, out)
                self.assertIn("[redacted]", out)

    def test_a_masked_value_is_masked_once(self):
        self.assertEqual(redact("api_key: " + F.FAKE_KEYS["anthropic"]), "api_key: [redacted]")
        self.assertEqual(redact("Authorization: " + F.FAKE_KEYS["bearer"]), "Authorization: [redacted]")

    def test_names_that_only_contain_key_or_pass_keep_their_value(self):
        for text in ("monkey: banana", "bypass=on", "passport: blue", "keyboard: us"):
            self.assertEqual(redact(text), text)


class SecondReviewLeakTest(unittest.TestCase):
    """Secret shapes the second review found unmasked. Every fake secret is assembled here, at run time."""

    def test_each_shape_is_masked(self):
        pw = "Hunter" + "2" + "horse"
        hexy = "".join("0123456789abcdef"[(i * 7 + 3) % 16] for i in range(24))
        cases = {
            "url with an empty user": ("redis://:" + pw + "@cache:6379/0", pw),
            "--password with a space": (f"mysqladmin --password {pw} status", pw),
            "--passwd": (f"tool --passwd {pw}", pw),
            "--pass": (f"openssl enc --pass {pw}", pw),
            "mysql -pPASS": (f"mysql -u root -p{pw} app", pw),
            "docker login -p": (f"docker login -u me -p {pw} registry", pw),
            "sshpass -p": (f"sshpass -p '{pw}' ssh host", pw),
            "the secret is": (f"The secret is {pw}.", pw),
            "the api key is": (f"the api key is {pw}", pw),
            "the password was": (f"the password was {pw}", pw),
            "the passphrase is": (f"The passphrase is: {pw}", pw),
            ".netrc line": (f"machine example.org login me password {pw}", pw),
            ".netrc default line": (f"default login me password {pw}", pw),
            "lowercase hex of 24": (f"session {hexy} expired", hexy),
            "lowercase hex of 20 after _": ("id_" + hexy[:20], hexy[:20]),
        }
        for name, (text, secret) in cases.items():
            with self.subTest(name=name):
                out = redact(text)
                self.assertNotIn(secret, out)
                self.assertIn("[redacted]", out)

    def test_near_misses_keep_their_text(self):
        for text in ("Reset the password from the settings page.", "Store the password in the vault.",
                     "commit 1a2b3c4 is on main", "Use the --pass-through mode.", "Run git log -p", "abcdefabcdefabcdefabcdef",
                     "12345678901234567890 rows"):
            with self.subTest(text=text):
                self.assertEqual(redact(text), text)


class PrivateDetailTest(unittest.TestCase):
    def test_emails_and_ip_addresses_are_masked(self):
        mail = "sam" + "@" + "example.org"
        self.assertEqual(redact(f"mail {mail} from 10.0.0.12 now"), "mail [redacted] from [redacted] now")


if __name__ == "__main__":
    unittest.main()
