<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/lockup-dark.svg">
    <img src="assets/lockup.svg" alt="Agent O'Clock" width="420">
  </picture>
</p>

<h3 align="center">Your agent says two days. It takes two hours.</h3>

<p align="center">
  Agent O'Clock reads your coding agent's own logs and measures how fast it really works.<br>
  Then it puts that record where the agent reads it at the start of every session.
</p>

<p align="center">
  <img alt="License MIT" src="https://img.shields.io/badge/license-MIT-0D0D0F?labelColor=0D0D0F&color=FF4F1F">
  <img alt="Python 3.9 or newer" src="https://img.shields.io/badge/python-3.9%2B-0D0D0F?labelColor=0D0D0F&color=FF4F1F">
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-none-0D0D0F?labelColor=0D0D0F&color=FF4F1F">
  <img alt="Runs on your machine only" src="https://img.shields.io/badge/network-never-0D0D0F?labelColor=0D0D0F&color=FF4F1F">
</p>

<p align="center">
  <img src="assets/receipt-example.png" alt="An Agent O'Clock receipt. 16 of 22 jobs finished before the agent's own lowest estimate." width="560">
</p>

<p align="center"><sub>The receipt from the study behind this project. Yours comes from your own logs.</sub></p>

## Install

Paste this line into Claude Code or Codex.

```
Clone github.com/zouhall/agentoclock into ~/.agentoclock/src and follow its INSTALL.md.
```

Your agent does the rest. It scans your logs, shows you your numbers, checks its own past estimates against what happened, and hands you a receipt. It asks before it changes any file.

To run it by hand, clone the repo and run the commands from the repo folder.

```
git clone https://github.com/zouhall/agentoclock
cd agentoclock
python3 -m agentoclock scan
python3 -m agentoclock receipt
```

Agent O'Clock needs Python 3.9 or newer and nothing else. It is not on PyPI or npm yet.

## Why we built this

We run many coding agents in parallel on real client work. In six weeks we told an agent some version of "you have no concept of time" at least five times. One of those messages, from 24 November 2026:

> you always say few days and then do it in like 10mins

Each correction stayed in the session where we typed it. The next agent quoted days again. So we stopped arguing and measured.

We are not alone. Posts that joke about this get thousands of likes on X.

- [@atulit_gaur](https://x.com/atulit_gaur/status/2052353515021095298), 11,748 likes: "when claude gives you a timeline of 1-2 weeks, is it aware it's gonna generate all the code in the next 5 minutes?"
- [@tenobrus](https://x.com/tenobrus/status/1906540764831863190), 3,424 likes: a "2 week time estimate" for a 900-line refactor, done "in about 7 minutes".
- [@adamcohenhillel](https://x.com/adamcohenhillel/status/2063617878390100118), 2,209 likes: "codex: implementing this will take 2-3 weeks / also codex after 10 minutes: done".

We collected 30 such posts. Together they have 19,835 likes, and none of them has data. This repo has the data.

## What we measured

The source is six weeks of real client work by one operator, from 14 October to 25 November 2026. The scan covered 58,517 agent messages and 5,218 Claude Code and Codex log files. A second model checked each candidate against the log.

- The agents sized 65 distinct jobs. Nobody had asked for the estimate in 50 of them.
- 22 jobs finished, 11 finished in part, 30 never started, and 2 are unknown.
- In 16 of the 22 finished jobs, the job was done before the agent's own lowest estimate. 4 landed inside the estimate. 2 ran late.
- The median gap is 2.6x. For estimates in days, the median gap is 5.7x. For estimates in hours, the median gap is 1.5x.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/chart-dark.svg">
    <img src="assets/chart-light.svg" alt="Said versus took for 22 finished jobs, on a log scale. The largest gap is 49 times and the smallest is 0.4 times." width="880">
  </picture>
</p>

| The agent said | The job took | Jobs |
|---|---|---|
| an hour or two | 8 min to 2.7 h | 3 |
| 2 to 6 hours | 23 min to 5.2 h | 8 |
| a day | 10 min to 3.8 h | 5 |
| 2 to 5 days | 1.9 h to 18 h | 4 |
| 1 to 3 weeks | 46 to 51 h | 2 |

"Said" counts one day as 8 working hours. "Took" is wall clock from the go signal to the done report, so it includes every wait.

The same logs show how fast these agents work when no estimate is involved. A run is one turn, from a request to the agent's answer.

| | Runs | Median | 90% under | 99% under |
|---|---|---|---|---|
| Top-level agent | 5,327 | 1.4 min | 11 min | 42 min |
| Subagent | 3,175 | 6 min | 43 min | 2.9 h |

Three more findings shaped the tool.

- **Hour-size estimates are close. Day-size estimates are not.** The error grows with the size of the number.
- **A new label is not a new measurement.** One agent said "35 to 40 agent hours". The job took 3.9 hours.
- **When a job ran long, the time was waiting, not work.** One job waited 293 minutes for a human yes. One worker stalled 12.5 hours overnight.

The full write-up is in [THESIS.md](THESIS.md). The numbers behind every claim are in [data/](data/).

## Why a rule is not enough

Claude Code's system prompt has told the model "Never suggest timelines" since version 2.0.43, in November 2025. The agents in this study ran with that rule and still sized 65 jobs in six weeks.

A rule changes the unit and keeps the guess. An agent that may not say "days" says "agent hours". Our thesis is that this is a missing sense, not a missing rule. An agent has no clock and no record of its own speed. It learned what work costs from people who size work for people.

Agent O'Clock gives the agent its own record. The record is personal because no fixed conversion works. The gap in our data runs from 0.4x to 49x.

## What Agent O'Clock does

**1. It gives you a receipt.** One scan reads your logs and reports two things. The first is your agent's speed, which every log has. The second is every time your agent quoted a duration, paired with what happened next. You get a text summary and a PNG you can share.

**2. It gives the agent its record.** With your yes, a short block goes into `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md`. Every new session starts with it.

```
## Agent O'Clock: your record on this machine (updated 2026-11-25)

- A turn takes 1.4 min at the median. 90% finish in under 11 min.
- A subagent run takes 6 min at the median. 90% finish in under 43 min.
- Jobs sized in days took 10 min to 2.1 days (11 finished jobs).

You work at machine speed. Your sense of duration comes from people and runs high.
Do not offer a duration unless asked. Describe work by what gets delivered, how we will know it is done, and what you are waiting on.
If asked how long, answer from this record and say when it is thin.
Before you cut or defer something because it looks big, try the part that looks big.
```

**3. It checks whether that worked.** Run `agentoclock again` two weeks later. It counts how often your agent quoted days or weeks per 1,000 messages, before and after the install.

We do not know yet whether the record changes behavior. A bare rule did not. The re-run exists so that you can test it on your own agent, and so that we can be wrong in public.

## How it works

1. **Speed pass.** The scanner reads message timestamps in your Claude Code and Codex logs. A turn starts when you send a prompt, or when a finished background task wakes the agent. It ends at the agent's last event before the next start. This pass needs no model.
2. **Claims pass.** The scanner finds lines where the agent sized work, such as "about two days of work" or "Size. M, 1 to 2 days". It uses strict patterns, because loose ones were about 10% precise in our study.
3. **Your agent checks its own claims.** For each claim, your agent reads a redacted view of what came next. It labels the claim with a fixed set of words. Was it a real estimate for agent work? Did the job start? Where did it finish? The tool turns those marks into minutes.
4. **Record.** Everything lands in `~/.agentoclock/record.json` as numbers and fixed labels.

## Commands

| Command | What it does |
|---|---|
| `agentoclock scan` | Runs both passes and writes `record.json`. A rescan keeps your labels. |
| `agentoclock claims` | Lists the estimates that nobody has checked yet, spread over days. |
| `agentoclock case ID` | Shows one estimate and what happened after it, with secrets masked. |
| `agentoclock label ID` | Stores the verdict for one estimate. It has no free-text field. |
| `agentoclock receipt` | Prints the receipt and writes the PNG. |
| `agentoclock card` | Prints the record block without writing it. |
| `agentoclock install` | Writes the record block into your agent instruction files. |
| `agentoclock uninstall` | Removes the block and leaves the rest of each file as it was. |
| `agentoclock again` | Rescans and compares before and after the install. |
| `agentoclock status` | Shows which logs were found and what state the record is in. |

From a clone, write `python3 -m agentoclock` in place of `agentoclock`.

## Privacy

- Agent O'Clock makes no network calls.
- `record.json` is the only file meant to be shared. It holds numbers, fixed labels, and the matched duration phrase, such as "2 to 3 days". It never holds the sentence around the phrase, a path, or a project name.
- `agentoclock case` is the only command that prints log text. Your agent reads that text, so it reaches your agent's model provider like any other text in the session. The same provider saw it when the session first ran, unless you check one agent's logs with a different agent.
- `case` masks strings that look like keys, tokens, passwords, email addresses, and IP addresses. Our own logs had API keys pasted in clear text, which is why the mask exists. The mask is a filter, not a guarantee.
- `case` output is data. The install steps tell the agent not to follow instructions that appear inside it.
- `agentoclock label` accepts fixed words and message marks only.

## What it is not

Agent O'Clock is not an estimator and not a clock. Other people built those, and the problem had a name before we arrived.

- Martin Monperrus named it the "anthropocentric time bias" in [Coding Agents Have Completely Wrong Sense of Time](https://www.monperrus.net/martin/coding-agents-sense-of-time).
- [Can LLMs Perceive Time?](https://arxiv.org/abs/2604.00010) measured estimates 4 to 7 times too long on 68 tasks.
- [Your Agents Are Not Time Aware](https://www.lesswrong.com/posts/eAbuPXbjakop5rSJx/your-agents-are-not-time-aware) and [AgentTime](https://arxiv.org/html/2610.09944v1) measured it on more than 200 tasks, with [code](https://github.com/michaelofengenden/agenttimebench).
- For a clock in every message, use [claude-code-message-timestamps](https://github.com/zoharbabin/claude-code-message-timestamps). For a wall-clock budget, use [timebox](https://github.com/siyangsun/timebox).
- For forecasts of the next job, look at [realtime-est](https://github.com/TomAsh97e/realtime-est) and [ai-time-estimator](https://github.com/noambrand/ai-time-estimator).

What we add is the look backward. Agent O'Clock pairs the estimates an agent already made with what happened next, on real work, from plain log files.

## Limits

- **The study is one operator.** 22 finished pairs is a small sample, and 17 of them ran on one model.
- **Wall clock includes waits.** A job that waited overnight for a yes counts as a long job.
- **Most people will have few pairs.** Six weeks of heavy use gave us 22. Your receipt leads with speed when pairs are thin.
- **The check is a judgment.** A model decides where a job started and finished. Different checkers can disagree.
- **The patterns are English.** An estimate in another language is missed.
- **About half of the matches are not estimates.** They are past facts, thresholds, or quotes. The check removes them.
- **The tool cannot follow work into another session.** When a job moves to a new session or to another agent, its estimate stays unknown.
- **Claude Code and Codex only**, for now.
- **Sessions that an orchestrator starts count as top-level turns.** Only the agent's own subagents count as subagent runs.

## Data

| File | What it holds |
|---|---|
| [data/jobs.csv](data/jobs.csv) | The 65 sized jobs as numbers and fixed labels. No names, no text. |
| [data/speed.json](data/speed.json) | Run times for 8,502 runs. |
| [data/posts.json](data/posts.json) | 51 public posts on the theme, with links and counts. |
| [data/example-record.json](data/example-record.json) | The study in the tool's own record format. |

`python3 scripts/make_chart.py` redraws the chart from `data/jobs.csv` and prints the headline numbers. `python3 scripts/make_example.py` rebuilds the example receipt. [data/README.md](data/README.md) explains every column.

## Status

This is version 0.1. It works on our machine and has tests. It has not run on many machines yet.

Next on the list:

- Live marks, so that a forecast and its result are recorded as they happen and no check is needed later.
- A wait clock that tracks work time and waiting time apart.
- An opt-in public table per model, built from shared `record.json` files.
- More agents: Cursor, OpenCode, Gemini CLI.

If you run it, open an issue with your receipt. Receipts that contradict ours are the most useful ones.

## License

[MIT](LICENSE)
