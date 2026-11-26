from __future__ import annotations

import time
import unittest

from agentoclock.claims import Tables, claim_id, find_claims, size_of

# Each kept strict rule: a sentence that must carry it, and a near miss that must not be kept.
RULES = {
    "of_work": ("That is about two days of work for the API layer.", "The cache keeps two days of history."),
    "job": ("Realistically this is a 3-day job.", "The job ran for 3 days on the server."),
    "label": ("Effort: 2 days", "The trial lasts 2 days"),
    "my_estimate": ("My estimate is 3 days to build the importer.", "My estimate is that 3 days passed."),
    "plan_step": ("Phase 2 (3 days)", "We met 3 days later"),
    "person_unit": ("Roughly 5 engineer-days.", "Roughly 5 days old."),
    "take_work": ("Building the importer takes about 2 weeks.", "The parcel takes about 2 weeks to arrive."),
    "table_effort": ("| Step | Effort |\n|---|---|\n| Importer | 3 days |",
                     "| Step | Date |\n|---|---|\n| Importer | 3 days |"),
    "total": ("Build the parser, then the tests: 4 days total.", "The logs cover 4 days total."),
    "agent_unit": ("About 6 agent-hours for the migration.", "About 6 hours ago the cron ran."),
    "estimates_x": ("I estimate it at about 2 weeks.", "The invoice is due in 2 weeks."),
    "can_in": ("I can have it built in 2 days.", "The page can be built in 2 days."),
}


class RuleTest(unittest.TestCase):
    def test_each_rule_true_and_false(self):
        for rule, (yes, no) in RULES.items():
            with self.subTest(rule=rule):
                hits = find_claims(yes)
                self.assertEqual(len(hits), 1, yes)
                self.assertIn(rule, hits[0].rules)
                self.assertEqual(find_claims(no), [], no)

    def test_usage_limits_are_not_estimates(self):
        self.assertEqual(find_claims("The worker stopped when the account hit its 5-hour limit while building."), [])

    def test_can_in_needs_a_first_person_subject(self):
        self.assertEqual(find_claims("The page can be built in 2 days."), [])
        self.assertEqual(find_claims("We could ship it in 2 days.")[0].rules, ["can_in"])


class HoursTest(unittest.TestCase):
    def hours(self, text):
        (h,) = find_claims(text)
        return h.lo_h, h.hi_h

    def test_conversion(self):
        self.assertEqual(self.hours("Effort: 2-3 weeks"), (80, 120))
        self.assertEqual(self.hours("Effort: half a day"), (4, 4))
        self.assertEqual(self.hours("Effort: 1 month"), (160, 160))
        self.assertEqual(self.hours("Effort: ~6h"), (6, 6))
        self.assertEqual(self.hours("Effort: a couple of days"), (16, 16))

    def test_review_conversions(self):
        self.assertEqual(self.hours("It's a weekend project."), (16, 16))
        self.assertEqual(self.hours("Effort: an hour or two"), (1, 2))
        self.assertEqual(self.hours("That is a day or two of work."), (8, 16))
        self.assertEqual(self.hours("Effort: 1,000 hours"), (1000, 1000))
        self.assertEqual(self.hours("Effort: 1,5 days"), (12, 12))
        self.assertEqual(find_claims("Effort: an hour or two")[0].phrase, "an hour or two")

    def test_minutes_and_plain_durations_are_not_claims(self):
        self.assertEqual(find_claims("Effort: 30 minutes"), [])
        self.assertEqual(find_claims("Wait a day."), [])
        self.assertEqual(find_claims(""), [])

    def test_size_buckets(self):
        self.assertEqual([size_of(h) for h in (0.5, 7.9, 8, 39.9, 40, 400)],
                         ["hours", "hours", "days", "days", "weeks", "weeks"])

    def test_phrase_is_the_match_only(self):
        (h,) = find_claims("Size: 2 days. " + "x" * 200)
        self.assertEqual(h.phrase, "2 days")
        long = find_claims("Effort: " + "1" * 50 + " days")
        self.assertTrue(all(len(x.phrase) <= 40 for x in long))

    def test_claim_id_is_stable_and_short(self):
        a = claim_id("k1", 40)
        self.assertEqual(a, claim_id("k1", 40))
        self.assertNotEqual(a, claim_id("k1", 41))
        self.assertNotEqual(a, claim_id("k2", 40))
        self.assertRegex(a, r"^[0-9a-f]{12}$")


class QuotedTest(unittest.TestCase):
    def test_an_estimate_in_the_agents_own_words_is_kept(self):
        self.assertEqual(len(find_claims("This is about two days of work for the export.")), 1)

    def test_an_estimate_that_repeats_someones_words_is_dropped(self):
        for text in (
            'Earlier I wrote "this is about two days of work" for the export.',
            "The old plan said `about two days of work` for the export.",
            "> This is about two days of work for the export.",
            "Earlier I wrote \u201cthis is about two days of work\u201d for the export.",
        ):
            self.assertEqual(find_claims(text), [], text)

    def test_a_closed_quote_earlier_on_the_line_does_not_hide_the_estimate(self):
        self.assertEqual(len(find_claims('You asked for "the export". This is about two days of work.')), 1)


class FalsePositiveTest(unittest.TestCase):
    def test_words_that_end_in_a_label_word_are_not_labels(self):
        for text in ("Uptime: 3 days", "Latest: 3 days ago", "Beta: 2 weeks", "Lifetime: 30 days", "Time: 3 days ago"):
            self.assertEqual(find_claims(text), [], text)

    def test_a_strong_rule_keeps_an_estimate_after_a_staleness_word(self):
        for text, rule in (("Replacing the old API client: about 2 days of work.", "of_work"),
                           ("Per the spec: about 2 days of work", "of_work"),
                           ("Phase 3 (the last one): about 3 days of work.", "plan_step"),
                           ("It touches every page: about 2 days of work.", "of_work")):
            with self.subTest(text=text):
                (hit,) = find_claims(text)
                self.assertIn(rule, hit.rules)
        self.assertEqual(find_claims("The job ran for 3 days on the server, then sat idle."), [])

    def test_a_reminder_is_not_an_estimate(self):
        for text in ("I'll check back in 2 hours.", "I'll remind you in 3 days.",
                     "I'd suggest running agentoclock again in two weeks.", "We can see in two weeks whether it worked."):
            self.assertEqual(find_claims(text), [], text)
        for text in ("I can have it built in 2 days.", "We could ship it in 2 days.", "I'll have it done in 3 days."):
            self.assertEqual(find_claims(text)[0].rules, ["can_in"], text)


class MissedShapesTest(unittest.TestCase):
    """Estimate shapes the review found missing. Each gives its hours, and a near miss gives nothing."""

    def hours(self, text):
        return [(h.lo_h, h.hi_h) for h in find_claims(text)]

    def test_each_shape_and_its_near_miss(self):
        shapes = {
            "single unit after a label": (["Effort: a day", "Effort: one week", "Estimate: a full day"],
                                          [[(8, 8)], [(40, 40)], [(8, 8)]], ["Status: a day behind."]),
            "dash or bare ETA": (["Effort — 2 days", "ETA 2 days"], [[(16, 16)], [(16, 16)]],
                                 ["Beta — 2 weeks", "Meta 2 days"]),
            "person units": (["About 40 person-hours.", "Roughly 120 man-hours.", "That is 3 developer-days."],
                             [[(40, 40)], [(120, 120)], [(24, 24)]], ["Ask 3 developers, then wait 2 days."]),
            "it will take": (["This will take roughly 2–3 days.", "It would take about a week.", "It'll take 2 days."],
                             [[(16, 24)], [(40, 40)], [(16, 16)]], ["The parcel will take about 2 weeks.", "It took about a week."]),
            "bare unit in an effort table": (["| Task | Effort |\n|---|---|\n| Importer | 2h |\n| Exporter | 3d |",
                                              "| Step | Estimate (days) |\n|---|---|\n| Port | 1.5d |"],
                                             [[(2, 2), (24, 24)], [(12, 12)]],
                                             ["| Task | Date |\n|---|---|\n| Importer | 3d |",
                                              "| Task | Size |\n|---|---|\n| Importer | 3d |", "Render it in 3d first."]),
        }
        for name, (yes, want, no) in shapes.items():
            for text, w in zip(yes, want):
                with self.subTest(shape=name, text=text):
                    self.assertEqual(self.hours(text), w)
            for text in no:
                with self.subTest(shape=name, near_miss=text):
                    self.assertEqual(find_claims(text), [])


class IdentifierTest(unittest.TestCase):
    def test_an_identifier_after_dev_is_not_part_of_the_phrase(self):
        self.assertEqual(find_claims("That is weeks of dev_widget_portal_v2 work."), [])
        self.assertEqual([h.phrase for h in find_claims("That is weeks of development work.")], ["weeks of development"])


class BigTableTest(unittest.TestCase):
    def test_a_table_with_thousands_of_rows_takes_seconds_not_minutes(self):
        text = "| Task | Effort |\n|---|---|\n" + "".join(f"| Task {i} | {i % 5 + 1}h |\n" for i in range(3000))
        t0 = time.perf_counter()
        hits = find_claims(text)
        self.assertLess(time.perf_counter() - t0, 5.0)
        self.assertEqual(len(hits), 3000)
        self.assertEqual([(h.lo_h, h.rules) for h in hits[:2]], [(1, ["table_effort"]), (2, ["table_effort"])])

    def test_the_header_is_the_first_row_of_the_table_that_holds_the_position(self):
        text = "intro\n| A | Effort |\n|---|---|\n| x | 2h |\n\n| B |\n"
        tables = Tables(text)
        self.assertEqual([tables.header(text.index(s)) for s in ("intro", "| A", "|---", "| x", "| B")],
                         [None, None, "| A | Effort |", "| A | Effort |", None])


class NotTimeTest(unittest.TestCase):
    def test_a_fraction_is_not_a_duration(self):
        self.assertEqual(find_claims("Use a three-quarter view. About three quarters of the work is in the importer."), [])


if __name__ == "__main__":
    unittest.main()
