# Data

This folder holds the numbers behind [THESIS.md](../THESIS.md) and the README. It holds no message text, no paths, and no project or client names.

## Where it comes from

One operator ran many coding agents on real client work from 14 October to 25 November 2026. A scanner read 58,517 agent messages and 5,218 Claude Code and Codex log files. It found 141 messages that looked like a time estimate. A second model checked each one against the log and labeled it. 86 were real estimates for agent work. Two of those were totals of other estimates and were dropped. The other 84 cover 65 distinct jobs.

## jobs.csv

One row per job.

| Column | Meaning |
|---|---|
| `job` | A row id, `j01` to `j65`. It carries no meaning. |
| `date` | The day the agent stated the estimate. |
| `model` | The model that stated it. Models outside the Claude and GPT families are `other`. |
| `subagent` | `1` when a subagent stated it, `0` when the top-level agent did. |
| `wording` | `plain` for "2 days", `agent` for "agent hours", `human` for "engineer-days". |
| `asked` | `yes` when the person asked for an estimate, `no` when the agent volunteered it. |
| `said_hours_low`, `said_hours_high` | The estimate in hours. One day is 8 hours, one week is 40, one month is 160. |
| `outcome` | `done`, `partly`, `not_started`, or `unknown`. |
| `took_wall_minutes` | Wall clock from the go signal to the done report. Empty unless `outcome` is `done`. |
| `times_stated` | How many messages repeated the same estimate. |
| `check_confidence` | How sure the checking model was about the row. It is not the agent's confidence. |

The gap for a finished job is `said_hours_low * 60 / took_wall_minutes`.

## speed.json

Run times with no estimate involved. A run is one turn, from a request to the agent's answer. `top` is the top-level agent, and `sub` is subagents.

## posts.json

51 public posts from X about agents and time estimates, kept by hand from 2,025 search results. `kind` is `joke`, `why`, `fix`, `harm`, or `research`. Counts are from the day of the search, 25 November 2026.

## example-record.json

The study converted to the `record.json` format that the tool writes. `scripts/make_example.py` builds it from `jobs.csv` and `speed.json`. The `phrase` field is rebuilt from the hour columns, so it is not a quote.

## Limits

- One operator, six weeks, mostly one model.
- Wall clock includes time spent waiting for a person or a usage limit.
- A model made each label, and a person did not recheck every row.
