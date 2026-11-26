from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import make_prompt  # noqa: E402

from agentoclock.cli import parser  # noqa: E402


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class PromptTest(unittest.TestCase):
    def test_the_long_prompt_is_built_from_the_install_steps(self):
        self.assertEqual(read("PROMPT.md"), make_prompt.build(), "run python3 scripts/make_prompt.py")

    def test_the_readme_carries_the_same_prompt(self):
        readme = read("README.md")
        self.assertEqual(make_prompt.readme_with(make_prompt.build(), readme), readme, "run python3 scripts/make_prompt.py")

    def test_every_command_the_prompt_names_exists(self):
        commands = set()
        for action in parser()._subparsers._group_actions:
            commands.update(action.choices)
        named = {word for line in make_prompt.build().splitlines() for word in
                 [part.split()[1] for part in line.split("`") if part.startswith("agentoclock ") and len(part.split()) > 1]}
        self.assertTrue(named)
        self.assertEqual(named - commands, set())


if __name__ == "__main__":
    unittest.main()
