# Agents quote human time for agent work

Status: problem statement, 25 Nov 2026. Agent O'Clock v0.1 is the first attempt at the fix, and it is untested on other machines. It covers the record and the default, and leaves the clock to tools that exist.

## The problem

An AI agent says "this is about two days of work". Then it does the work in two hours.

The agent learned what work costs from people who size work for people. It has no clock and no record of its own speed. So it quotes a human number for a job it will do at machine speed, and it says the number with full confidence.

The number is not harmless. People and agents make decisions with it.

## Evidence

### One operator's sessions, measured

Source: six weeks of real client work by one person who runs many agents (14 Oct to 25 Nov 2026). The scan covered 58,517 agent messages and 5,218 Claude Code and Codex log files. Each candidate was checked against the log by a second model.

- 141 candidate messages held 86 real work estimates. Two of those were totals of other estimates and were dropped. The other 84 cover 65 distinct jobs.
- In 50 of the 65 jobs, nobody asked for the estimate.
- Of the 65 jobs, 40 were sized with no unit owner, 22 in "agent hours", and 3 in "engineer-days".
- 22 jobs finished, 11 finished in part, 30 never started, and 2 are unknown.

For the 22 finished jobs, "said" counts a day as 8 working hours and "took" is wall clock from the go signal to the done report.

- The agent said more than the job took in 16 of 22.
- The median gap is 2.6x. For day-size estimates the median is 5.7x. For hour-size estimates the median is 1.5x.
- The range is 0.4x to 49x. 16 jobs finished before the low end of the estimate, 4 finished inside the estimated range, and 2 finished late.

| The agent said | The job took | Jobs |
|---|---|---|
| an hour or two | 8 min to 2.7 h | 3 |
| 2 to 6 hours | 23 min to 5.2 h | 8 |
| a day | 10 min to 3.8 h | 5 |
| 2 to 5 days | 1.9 h to 18 h | 4 |
| 1 to 3 weeks | 46 to 51 h | 2 |

Single cases:

- "A 1-day test" took 10 minutes.
- "About one day of work" took 29 minutes.
- "About two days of work with tests" took 1 hour 58 minutes, with 51 of 51 tests passing.
- "35 to 40 agent hours" took 3.9 hours. The words "agent hours" did not make the number right.
- "About 78 engineer-days" for 400 fixes: parallel agents closed 326 of them in 10.9 hours.

The same store also shows how fast the agents are, with no estimate involved. A run is one turn, from a request to the agent's answer.

- 5,327 top-level runs: the median took 1.4 minutes, 90% took under 11 minutes, and 99% took under 42 minutes. 0.4% took over an hour.
- 3,175 subagent runs: the median took 6 minutes, 90% took under 43 minutes, and 99% took under 2.9 hours.

Two more facts matter for a fix:

- **When a job ran long, the time was waiting, not work.** One job waited 293 minutes for a human yes. Two jobs stalled about 1 hour 45 minutes on a usage limit. One worker stalled 12.5 hours overnight.
- **The correction did not carry.** The operator told agents "you have no concept of time" or the same idea at least five times in six weeks. The lesson stayed in one project's memory. Other agents kept quoting days.

### X

A search pulled 2,025 posts. 51 were kept by hand: 30 jokes, 9 explanations, 8 fixes people use, 2 on harm, and 2 on research.

- The 30 jokes have 19,835 likes and 932,000 views. 23 of them are from July to November 2026.
- [@atulit_gaur](https://x.com/atulit_gaur/status/2052353515021095298), 11,748 likes: "when claude gives you a timeline of 1-2 weeks, is it aware it's gonna generate all the code in the next 5 minutes?"
- [@tenobrus](https://x.com/tenobrus/status/1906540764831863190), 3,424 likes: a "2 week time estimate" for a 900-line refactor, done "in about 7 minutes".
- [@adamcohenhillel](https://x.com/adamcohenhillel/status/2063617878390100118), 2,209 likes: "codex: implementing this will take 2-3 weeks / also codex after 10 minutes: done".
- [@om_patel5](https://x.com/om_patel5/status/2052927253302935912): the agent says "this would take a developer weeks" and then offers a shortcut instead of building it.
- [@gregce10](https://x.com/gregce10/status/2111135852537524512) gives Claude its own session traces and timestamps. He reports estimates within 10 points after that.

None of the 30 joke posts has data.

### Research

["Your Agents Are Not Time Aware"](https://www.lesswrong.com/posts/eAbuPXbjakop5rSJx/your-agents-are-not-time-aware) (MATS, 14 Aug 2026) ran Claude Code and Codex on 235 tasks.

- Both agents predict their own run time too high: Fable 5 by 3.1x and GPT-5.6 Sol by 9.9x on successful runs. The error is worst on short tasks.
- The guess is close to flat. Both agents like "about an hour and a half", whatever the task.
- With timestamps or a clock tool in view, agents report elapsed time right almost every time. With timestamps removed, the error doubles.
- Agents copy each other. After it sees a peer's estimate, an agent's own guess lands within 2 minutes of it.

## Prior work

A search on 25 Nov 2026 covered 63 GitHub queries, 172 issues, and 2,531 X posts across two pulls, the 2,025 above plus a second search. The problem is named, measured in labs, and partly tooled. No project found has field data or wide use.

**Named.** Martin Monperrus calls it the "anthropocentric time bias" in ["Coding Agents Have Completely Wrong Sense of Time"](https://www.monperrus.net/martin/coding-agents-sense-of-time). His post lists these fixes: ban the unit, inject elapsed time on each turn, timestamp tool results, and log durations to feed them back.

**Measured in labs.**

- ["Can LLMs Perceive Time?"](https://arxiv.org/abs/2604.00010) (Garikaparthi, ICLR 2026 workshop): 68 tasks, estimates 4 to 7 times too long, 5 to 10 times in agent settings.
- ["AgentTime: Can Agents Estimate and Control Their Own Runtime?"](https://arxiv.org/html/2610.09944v1) (October 2026, [code](https://github.com/michaelofengenden/agenttimebench)): 222 tasks. This paper grew from the MATS study above. Its authors report that the GPT-6 family leads on time awareness.

**The vendor rule.** Claude Code 2.0.43 (November 2025) added a "Planning without timelines" section to its system prompt: "Never suggest timelines like 'this will take 2-3 weeks'". The line is not in version 2.1.325, from November 2026. This study did not check which sessions ran with it. Three issues on `anthropics/claude-code` report the problem: [#8952](https://github.com/anthropics/claude-code/issues/8952) and [#55576](https://github.com/anthropics/claude-code/issues/55576) were closed as not planned, and [#107727](https://github.com/anthropics/claude-code/issues/107727) is open. A request for timestamps, [#44763](https://github.com/anthropics/claude-code/issues/44763), has 43 comments.

**Tools.**

- Clock: [claude-code-message-timestamps](https://github.com/zoharbabin/claude-code-message-timestamps) has 81 stars. At least five smaller hooks do the same. [timebox](https://github.com/siyangsun/timebox) gives Claude a wall-clock budget.
- Forecasts from your own history: [realtime-est](https://github.com/TomAsh97e/realtime-est) (0 stars, 2 Nov 2026) and [ai-time-estimator](https://github.com/noambrand/ai-time-estimator) (6 stars, 14 Nov 2026). Both make Claude count the work, convert the count with speeds measured on your machine, and score each forecast afterward.
- Rules: 803 public `CLAUDE.md` files and 780 `AGENTS.md` files contain the words "time estimates". That count includes copies of the system prompt.

**What the search did not find.**

- Field data from real work. Every number above comes from a benchmark or a single story.
- A look backward. No tool pairs the claims an agent already made with what happened next.
- Support for an agent other than Claude Code.
- A test of the claim that big estimates kill big work. The data here does not support that claim.

## Why it happens

1. **The prior is human.** Estimates in training text come from people who size work for people.
2. **There is no clock.** The agent does not see time pass unless the tool around it prints the time.
3. **There is no record.** The agent never sees what its last estimate turned into.
4. **It is a habit.** Plans written by people carry estimates, so the agent adds one unasked.
5. **A new label is not a new measurement.** "Agent hours" changes the word and keeps the guess.

## What it costs

- **Decisions.** 30 of 65 sized jobs never started, and 15 of those were sized at a day or more. Several were options the agent advised against with a big number attached, such as "months of work" or "1 to 2 weeks". In one case the agent called two features "not realistic before Wednesday", then built and tested both about 1 hour 20 minutes later. The logs do not prove that the number caused each no. The rates do not show it either: 52% of jobs sized at 4 hours or less never started, against 41% of jobs sized at 4 to 24 hours and 45% of larger jobs.
- **Plan shape.** The agent writes phases, weeks, and sprints for work that fits one session.
- **Control.** An agent that cannot feel time cannot follow "take 30 minutes on this".
- **Attention.** The person re-teaches the same lesson in each new session.

## Thesis

Time-blindness is a missing sense, not a missing rule.

A rule that says "do not estimate in days" changes the unit and keeps the guess. An agent needs three things that it does not have today:

1. **A clock.** It must see what time it is and how long its last run took. A clock fixes reports of elapsed time and makes a time budget possible. It does not fix the first guess.
2. **Its own record.** It must see how fast it runs and what its past estimates turned into, on this machine, for this person. The record is what improves a forecast.
3. **Humility by default.** It knows that it is fast and that its instinct for duration is wrong. So it does not volunteer a size, and it never states a big number with confidence. This default stops the habit.

These are three fixes for three problems. A test must run each one alone before anyone claims that all three are needed.

The record must be personal. A fixed conversion factor fails because the spread is 0.4x to 49x. So the agent must fetch its own numbers from its own history, and it must do that itself when the fix is installed.

The record must start with raw speed. Six weeks of heavy use produced only 22 finished pairs of estimate and result, so most people will have none. Every log has run times.

## What a fix must do

- **Install with one paste.** The person pastes one prompt. The agent then reads its own history on that machine and shows the person their own numbers. gstack and gbrain install this way.
- **Stay local.** The tool makes no network calls, and nothing is shared unless the person chooses to share. One local scanner is the only thing that reads messages. Its output holds numbers, fixed labels and the matched duration phrase, because masking alone cannot make an excerpt safe.
- **Work from plain log files.** Claude Code and Codex come first. It must not depend on one vendor.
- **Keep the rule short.** Know that you are fast. Know your record. Do not state big numbers with confidence.
- **Be measurable.** The same audit, run again later, shows whether the gap closed.

## Open questions

1. What should an agent say when it would have given a duration?
2. How does the record stay fresh without a costly labeling pass?
3. How does the fix reach an agent whose tool has no hooks?
4. What does a new user see before they have any history?
5. How do you stop a size from steering a decision to cut or defer work?
6. Waits cause the long runs. Can an agent size the waits and not the work?
7. What makes a person share their own result?
8. What would a lab need in order to fix this in training?

## Data

- [data/jobs.csv](data/jobs.csv) has the 65 jobs as numbers only, with no names.
- [data/speed.json](data/speed.json) has the run times.
- [data/posts.json](data/posts.json) has the 51 posts with links and counts.
- Two other models reviewed a draft of this document. Their corrections are in the text: the count of 84 estimates, the flat start rates, the split into three fixes, and the rule that the record starts with raw speed.
