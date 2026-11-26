# Agent O'Clock: steps for the agent

The person pasted one line that asked you to set up Agent O'Clock. Follow these steps in order. Run every command yourself. Show the person what each step prints.

## Privacy rules

- Nothing leaves this machine. The tool makes no network calls.
- The tool only reads the logs. It writes in `~/.agentoclock` and, after the person says yes, in the agent instruction files.
- `record.json` is the only file meant to be shared. It holds numbers, fixed labels and the short duration phrase. It holds no paths, no project names and no message text.
- `claims.jsonl` is a local working file. It points into the logs. Do not share it.
- `agentoclock case` prints parts of real messages. It masks anything that looks like a key or token. Still, do not paste its output anywhere outside this session.

## 1. Check Python

Run `python3 --version`. You need 3.9 or newer. If `python3` is missing, try `python --version`.

Run the tool in one of these ways:

- `npx agentoclock <command>` (needs Node and Python)
- `pipx run agentoclock <command>` or `pip install agentoclock`, then `agentoclock <command>`

The steps below write `agentoclock`. Use the form that works here.

## 2. Scan

Run `agentoclock scan`.

It reads the Claude Code logs (`~/.claude*/projects`) and the Codex logs (`~/.codex*/sessions`). On a busy machine it takes under a minute.

## 3. Show the summary

Show the person the summary that `scan` printed. Say in one or two sentences what stands out, such as the median turn time and how many day-size estimates were found.

## 4. Label the estimates

Run `agentoclock claims --limit 12`. It lists estimates nobody has labeled yet, newest first.

For each id:

1. Run `agentoclock case <id>`. Read the estimate, the prompt before it and the timeline after it. Add `--more` to see every later message.
2. Decide the kind, and for `agent_work` the outcome.
3. Run `agentoclock label <id> --kind <kind> [--outcome <outcome>] [--asked yes|no] [--start mNN] [--done mNN]`.

| Kind | Use it when |
|---|---|
| `agent_work` | The agent says how long a piece of work takes, and an agent could do that work. |
| `human_or_external` | The time belongs to people or outside parties: a client team, an app review, shipping, the person's own manual work. |
| `offer_copy` | Marketing or pricing text, or someone else's quoted estimate. |
| `past_fact` | Time already spent or elapsed, a data window, an age. |
| `not_estimate` | Anything else. |

| Outcome (only for `agent_work`) | Use it when |
|---|---|
| `done` | A later message shows that same work finished. |
| `partly` | Part of it finished. |
| `not_started` | It was never approved, or was dropped or deferred. |
| `unknown` | The log does not say. |

- `done` needs `--done mNN`. Pick the marker from the `case` timeline where the person or the agent confirmed the work was finished.
- `--start mNN` is where the work began, such as the person's go-ahead. Leave it out when the agent started right after the estimate.
- `--asked yes` when the person asked for the estimate. The default is `no`.
- Do not guess. If the timeline does not show the work finishing, use `unknown`.

## 5. Make the receipt

Run `agentoclock receipt`. Show the person the text it prints and the image path.

## 6. Ask before you install

Run `agentoclock card` and show the person the block.

Ask the person if you may add it to their agent instruction files (`~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md`). Only run `agentoclock install` after they say yes. `agentoclock install --dry-run` shows what would change.

The block sits between `<!-- agentoclock:start -->` and `<!-- agentoclock:end -->`. The rest of each file stays as it was. `agentoclock uninstall` removes it.

## 7. Tell them how to check it worked

Tell the person: run `agentoclock again` in two weeks. It rescans and shows how many day-size estimates the agent made per 1,000 messages before and after the install. It also refreshes the block with the new numbers.
