from __future__ import annotations

import os
import tempfile
import unittest

from agentoclock import block


def rec(sub_turns=25, pairs=()):
    return {
        "generated_at": "2026-11-26T10:00:00Z",
        "speed": {"top": {"turns": 100, "p50_min": 1.4, "p90_min": 10.8},
                  "sub": {"turns": sub_turns, "p50_min": 6.0, "p90_min": 130.0}},
        "pairs": list(pairs),
    }


def done(size, took):
    return {"size": size, "outcome": "done", "took_min": took}


class RenderTest(unittest.TestCase):
    def test_durations(self):
        cases = {8: "8 min", 1.4: "1.4 min", 114: "1.9 h", 60: "1 h", 3024: "50.4 h", 1440: "24 h", 8640: "6 days", 0.04: "0 min"}
        for minutes, text in cases.items():
            self.assertEqual(block.fmt_duration(minutes), text)

    def test_block_lines(self):
        text = block.render(rec())
        self.assertTrue(text.startswith(block.START + "\n## Agent O'Clock: your record on this machine (updated 2026-11-26)"))
        self.assertTrue(text.endswith(block.END))
        self.assertIn("- A turn takes 1.4 min at the median. 90% finish in under 10.8 min.", text)
        self.assertIn("- A subagent run takes 6 min at the median. 90% finish in under 2.2 h.", text)
        self.assertNotIn("Jobs sized", text)

    def test_conditional_lines(self):
        self.assertNotIn("subagent run", block.render(rec(sub_turns=19)))
        pairs = [done("days", 10), done("weeks", 2900), done("days", 120), done("hours", 8), done("hours", 30),
                 {"size": "hours", "outcome": "partly", "took_min": None}]
        text = block.render(rec(pairs=pairs))
        self.assertIn("- Jobs sized in days took 10 min to 48.3 h (3 finished jobs).", text)
        self.assertNotIn("Jobs sized in hours", text)
        text = block.render(rec(pairs=pairs + [done("hours", 200)]))
        self.assertIn("- Jobs sized in hours took 8 min to 3.3 h (3 finished jobs).", text)


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "CLAUDE.md")
        self.block = block.render(rec())

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, data: bytes):
        with open(self.path, "wb") as f:
            f.write(data)

    def get(self) -> bytes:
        with open(self.path, "rb") as f:
            return f.read()

    def test_uninstall_is_byte_identical(self):
        originals = [b"", b"abc", b"abc\n", b"abc\n\n", b"# Rules\r\n\r\nBe kind.\r\n", "café\n".encode()]
        for original in originals:
            with self.subTest(original=original):
                self.put(original)
                self.assertIn(block.install(self.path, self.block), ("created", "appended"))
                self.assertTrue(block.uninstall(self.path))
                self.assertEqual(self.get(), original)

    def test_install_is_idempotent_and_replaces_in_place(self):
        self.put(b"top\n\n<!-- agentoclock:start -->\nold\n<!-- agentoclock:end -->\n\nbottom\n")
        self.assertEqual(block.install(self.path, self.block), "replaced")
        once = self.get()
        self.assertTrue(once.startswith(b"top\n\n<!-- agentoclock:start -->\n## Agent"))
        self.assertTrue(once.endswith(b"<!-- agentoclock:end -->\n\nbottom\n"))
        self.assertEqual(block.install(self.path, self.block), "unchanged")
        self.assertEqual(self.get(), once)

    def test_missing_file_is_created(self):
        self.assertEqual(block.install(self.path, self.block), "created")
        self.assertEqual(self.get(), (self.block + "\n").encode())

    def test_dry_run_writes_nothing(self):
        self.put(b"keep\n")
        self.assertEqual(block.install(self.path, self.block, dry_run=True), "appended")
        self.assertEqual(self.get(), b"keep\n")

    def test_broken_markers_stop_install_and_uninstall_and_leave_the_file_alone(self):
        S, E = block.START, block.END
        broken = [
            f"A\n{S}\nB keep me\nC keep me\n",
            f"A\n{E}\nB keep me\n",
            f"A\n{E}\nB\n{S}\nC\n",
            f"{S}\nold\n{E}\n\n{S}\nolder\n{E}\n",
            f"{S}\n{S}\nB\n{E}\n",
            f"A\r\n{S}\r\nB keep me\r\n",
        ]
        for text in broken:
            with self.subTest(text=text):
                self.put(text.encode())
                with self.assertRaises(block.BlockError):
                    block.install(self.path, self.block)
                with self.assertRaises(block.BlockError):
                    block.uninstall(self.path)
                with self.assertRaises(block.BlockError):
                    block.has_block(self.path)
                self.assertEqual(self.get(), text.encode())

    def test_a_marker_inside_a_sentence_is_plain_text(self):
        original = f"Never write `{block.START}` by hand.\nSee {block.END} too.\n".encode()
        self.put(original)
        self.assertEqual(block.install(self.path, self.block), "appended")
        self.assertTrue(block.uninstall(self.path))
        self.assertEqual(self.get(), original)

    def test_a_crlf_block_is_found_and_replaced(self):
        self.put(f"top\r\n{block.START}\r\nold\r\n{block.END}\r\nbottom\r\n".encode())
        self.assertEqual(block.install(self.path, self.block), "replaced")
        self.assertTrue(self.get().endswith(f"{block.END}\r\nbottom\r\n".encode()))

    def test_uninstall_keeps_the_lines_around_a_block_apart(self):
        cases = [
            ("# My rules\n" + self.block + "\n## Section\n", "# My rules\n## Section\n"),
            (self.block + "\n# Rules\n", "# Rules\n"),
            ("top\n\n" + self.block + "\n\nbottom\n", "top\n\nbottom\n"),
            ("top\r\n\r\n" + self.block + "\r\n\r\nbottom\r\n", "top\r\n\r\nbottom\r\n"),
        ]
        for before, after in cases:
            with self.subTest(before=before[:12]):
                self.put(before.encode())
                self.assertTrue(block.uninstall(self.path))
                self.assertEqual(self.get().decode(), after)

    def test_markers_inside_a_code_fence_are_the_persons_example(self):
        S, E = block.START, block.END
        for fence, close in (("```", "```"), ("~~~", "~~~"), ("````markdown", "````")):
            original = f"# Rules\n\nThe block looks like this:\n\n{fence}\n{S}\nexample\n{E}\n{close}\n\nBe kind.\n"
            with self.subTest(fence=fence):
                self.put(original.encode())
                self.assertFalse(block.has_block(self.path))
                self.assertEqual(block.install(self.path, self.block), "appended")
                self.assertEqual(block.install(self.path, self.block), "unchanged")
                self.assertEqual(self.get().decode().count(S), 2)
                self.assertTrue(block.uninstall(self.path))
                self.assertEqual(self.get(), original.encode())
                self.assertFalse(block.uninstall(self.path))

    def test_a_fenced_example_beside_a_real_block_is_left_alone(self):
        S, E = block.START, block.END
        example = f"```\n{S}\nexample\n{E}\n```\n"
        self.put((example + f"\n{S}\nold\n{E}\n").encode())
        self.assertEqual(block.install(self.path, self.block), "replaced")
        self.assertEqual(self.get().decode(), example + "\n" + self.block + "\n")

    def test_a_fence_that_never_closes_does_not_hide_the_block(self):
        self.put(b"```\nunclosed\n")
        self.assertEqual(block.install(self.path, self.block), "appended")
        self.assertEqual(block.install(self.path, self.block), "unchanged")
        self.assertTrue(block.uninstall(self.path))
        self.assertEqual(self.get(), b"```\nunclosed\n")

    def test_a_byte_order_mark_before_the_start_marker_is_kept(self):
        bom = "\ufeff".encode()
        self.put(bom + (block.render(rec(sub_turns=5)) + "\n").encode())
        self.assertTrue(block.has_block(self.path))
        self.assertEqual(block.install(self.path, self.block), "replaced")
        self.assertEqual(self.get(), bom + (self.block + "\n").encode())
        self.assertEqual(block.install(self.path, self.block), "unchanged")
        self.assertTrue(block.uninstall(self.path))
        self.assertEqual(self.get(), bom)

    def test_symlink_stays_a_symlink(self):
        real = os.path.join(self.tmp.name, "shared.md")
        with open(real, "w") as f:
            f.write("shared\n")
        os.symlink(real, self.path)
        block.install(self.path, self.block)
        self.assertTrue(os.path.islink(self.path))
        with open(real) as f:
            self.assertIn(block.START, f.read())


class DefaultTargetsTest(unittest.TestCase):
    def test_one_file_per_agent_folder_and_linked_files_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b, c, x, y = (os.path.join(tmp, n) for n in ("claude", "claude-2", "claude-3", "codex", "codex-2"))
            for d in (a, b, c):
                os.makedirs(os.path.join(d, "projects"))
            os.makedirs(os.path.join(x, "sessions"))
            os.makedirs(os.path.join(y, "archived_sessions"))
            with open(os.path.join(a, "CLAUDE.md"), "w") as f:
                f.write("rules\n")
            os.symlink(os.path.join(a, "CLAUDE.md"), os.path.join(b, "CLAUDE.md"))
            got = block.default_targets({"claude_code": [a, b, c], "codex": [x, y]})
            self.assertEqual(got, [os.path.join(a, "CLAUDE.md"), os.path.join(c, "CLAUDE.md"), os.path.join(x, "AGENTS.md"),
                                   os.path.join(y, "AGENTS.md")])

    def test_a_folder_without_logs_gets_no_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            router, old, codex = (os.path.join(tmp, n) for n in (".claude-code-router", ".codex-old", ".codex"))
            os.makedirs(os.path.join(router, "plugins"))
            os.makedirs(os.path.join(old, "log"))
            os.makedirs(os.path.join(codex, "sessions"))
            got = block.default_targets({"claude_code": [router], "codex": [old, codex]})
            self.assertEqual(got, [os.path.join(codex, "AGENTS.md")])


if __name__ == "__main__":
    unittest.main()
