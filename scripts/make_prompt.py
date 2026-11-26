"""Build the long setup prompt from INSTALL.md, so the two can never disagree.

usage: python3 scripts/make_prompt.py
Writes PROMPT.md and refreshes the copy of it inside README.md.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = "https://github.com/zouhall/agentoclock"
START, END = "<!-- prompt:start -->", "<!-- prompt:end -->"

HEAD = """Set up Agent O'Clock for me on this machine.

Agent O'Clock reads my Claude Code and Codex logs. It measures how fast you really work, checks your past time estimates against what happened, and makes a receipt. It runs on this machine only and makes no network calls.

## 0. Get the tool

- If the folder `~/.agentoclock/src` does not exist, run `git clone {repo} ~/.agentoclock/src`.
- If it exists, run `git -C ~/.agentoclock/src pull`.
- Run every command below from `~/.agentoclock/src`.

In the steps below, "the person" is me. Follow the steps in order. Run every command yourself. Show me what each step prints, except in step 4, where one line per estimate is enough.

"""


def build():
    with open(os.path.join(ROOT, "INSTALL.md"), encoding="utf-8") as f:
        steps = f.read()
    return HEAD.format(repo=REPO) + steps[steps.index("## Privacy rules"):]


def readme_with(prompt, readme):
    a, b = readme.index(START) + len(START), readme.index(END)
    return readme[:a] + "\n\n````\n" + prompt.rstrip("\n") + "\n````\n\n" + readme[b:]


def main():
    prompt = build()
    with open(os.path.join(ROOT, "PROMPT.md"), "w", encoding="utf-8") as f:
        f.write(prompt)
    path = os.path.join(ROOT, "README.md")
    with open(path, encoding="utf-8") as f:
        readme = f.read()
    with open(path, "w", encoding="utf-8") as f:
        f.write(readme_with(prompt, readme))
    print("PROMPT.md: %d lines, %d characters" % (prompt.count("\n"), len(prompt)))


if __name__ == "__main__":
    main()
