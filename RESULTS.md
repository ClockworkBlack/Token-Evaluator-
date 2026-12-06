# Test results

Run on 6 December 2026 in a cloud workspace with Claude Code 2.1.337 signed in to a subscription account. Every figure below comes from a file in `tests/`, named in its section, and each section says how to recompute it. "Measured" means read from Claude Code's own logs or output, not typed in by a model.

## The seven gaps, in short

| # | Gap | Now measured | Still untested |
|---|---|---|---|
| 1 | Plan limits never read live; no figure for one percent | Real readings three ways; one percent of the weekly window cost $7, $12, $12 and $9 of list-price usage in four intervals | A 5-hour window (this account reports none); usage elsewhere on the account; other plans |
| 2 | The estimate rests on a guessed request count | The guess measured on 8 tasks; a gate that measures everything but the count | Steps of dozens of requests |
| 3 | Stop and resume used simulated numbers | A real measured stop, sealed handoffs, two scheduled `claude -p` resumes that ran and finished, a kill mid-step, 30 permission cases with no hang | A real plan-limit error in the middle of a step |
| 4 | Counter proven on one request | Exact on long, subagent, resumed, forked and compacted sessions, and on 430 of 433 real sessions (the other 3 exact after one documented addition) | Other Claude Code versions |
| 5 | Model tiers not shown necessary; effort and subagent model unconfirmed | Effort and subagent model confirmed from real logs; the one task kind that separated the models is fixed by one sentence in the prompt | Tier D (Fable); long design work |
| 6 | Checks prove files intact, not content right | The seal's cross-checks refused a real model's incomplete handoff twice; 17 of 17 planted bugs caught | Free text in a handoff cannot be checked by a script |
| 7 | Light mode untested | 16 real light-mode runs, all graded correct; overhead measured | Tasks other than the one used |

The tests changed the skill in several places. The main ones: per-model token weights and a dollar column (the flat weight was wrong for three of four models), rules added to the prompt of an unattended resume, a one-line measured spend report, and the routing rules (a "read the documentation first" sentence replaced a rule that sent definition-dependent work to Opus).

## Scripts: `skill/.../scripts/selftest.py`, `tests/mutation/`, `tests/scale/`

- 108 of 108 offline checks pass on Python 3.8.20, 3.9.25, 3.11.18, 3.12.3 and 3.13.18. With the `zstandard` package installed, the compressed Codex log check also passes; without it, the self-test checks that such a log is reported as unread instead of silently dropped.
- 17 deliberate bugs were planted one at a time in copies of the scripts. The self-test caught all 17 (1 to 7 failing checks each). The first pass caught 15; two checks were added for the two it missed. Run `python3 tests/mutation/mutate.py`.
- A synthetic log of 100,000 requests (120,000 rows, 4 models, 40 sessions) was totalled exactly, per model and per column, in 2 seconds. Run `python3 tests/scale/scale.py`.
- `selftest.py --live` sends one real request and compares the counter with Claude Code's own usage figures. It passed (see the end of this file).

## 1. Plan limits and what one percent is worth: `tests/live/limits/`

**Readings.** The plan reading was taken from real Claude Code three ways: the status line's real input (6 captured inputs in `statusline_real_input.jsonl`; the first of a session carries no limits, the rest do), `token_counter.py limits --probe` (one small Haiku request, `limits_probe.txt`), and `tbr.py schedule --at auto`, which took the reset time from the reading and printed `RESUME AT 2026-12-13T11:05` with a note that the window was only 12% used (`schedule_auto.txt`).

This account reports one window, the weekly one, in whole percents. A 5-hour window never appeared, so that path is covered only by the offline checks.

**One percent in dollars.** Every test run logged the plan reading (451 readings by the end, `plan_readings.jsonl`). The reading rose from 9% to 14%, which gives four full one-percent intervals. For each, `per_percent.py` adds up every request this machine logged between the two ticks. The range is "requests certainly inside" to "requests possibly inside".

| Interval | Minutes | List price | Weighted tokens | Raw tokens |
|---|---|---|---|---|
| 10% to 11% | 13.6 | $6.81 to $7.06 | 1.76M to 1.87M | 8.5M to 9.2M |
| 11% to 12% | 12.4 | $11.52 to $11.89 | 6.84M to 6.96M | 23.4M to 24.2M |
| 12% to 13% | 15.5 | $11.45 to $11.61 | 2.59M to 2.64M | 23.0M to 23.3M |
| 13% to 14% | 14.8 | $9.46 | 4.12M to 4.13M | 22.8M |

So one percent of this account's weekly window was $7 to $12 of list-price usage. Dollars varied 1.7 times between intervals, weighted tokens 3.9 times and raw tokens 2.8 times, so dollars are the least bad unit. Three things limit this figure:

- The second and fourth intervals each leave out one request that Claude Code had not yet logged: a compaction that read at least 371,563 and 367,935 tokens on Fable (about $0.07 each if read from cache, about $3 each if not).
- Usage of the same account outside this machine counts toward the percent and is invisible here. If there was any, the true figure per percent is higher.
- Four intervals on one account on one day. Another plan will differ.

A plan-percent budget of less than about 3 points therefore cannot be gated on the reading. The skill converts it to dollars.

**Prices.** `prices.py` prices every finished session from the counter's table and compares it with the cost Claude Code recorded for the same session: 439 per-model session totals (Haiku 277, Sonnet 113, Opus 48, Fable 1), largest difference under a millionth of a cent. The table: per million input tokens, Haiku 5.5 $0.10, Sonnet 5.5 $2, Opus 5.5 $4, Fable 5.2 $8; a cache read costs 0.1 of input on Haiku, 0.05 on Sonnet and Opus, 0.025 on Fable; a 5-minute cache write 1.25, a 1-hour write 2, output 5. The Fable row rests on one session of two requests. Only 8 of the totals include a 5-minute cache write. These are Claude Code's list prices, not what a subscription charges.

## 2. The estimate and the request count: `tests/turns/`, `tests/estimate/`

The formula needs the number of requests, T, which is a judgment. Three models each predicted T for 8 small tasks; Haiku and Sonnet then did each task 2 to 4 times (38 executions, 2 to 7 requests each). Run `python3 tests/turns/analyze.py`.

| Predicted by | Executions | Median actual / predicted | Largest | Actual above 1.5 times predicted |
|---|---|---|---|---|
| Sonnet | 38 | 0.88 to 0.90 | 1.67 | 1 of 38 |
| Opus | 38 | 0.80 | 1.67 | 1 of 38 |
| Haiku | 38 | 1.17 | 3.50 | 14 of 38 |

Sonnet and Opus were close and slightly high. Haiku's figure was more than 1.5 times too low in over a third of executions, so the skill tells a Haiku session to double its figure. In a real full-mode run a step predicted at 6 requests took 1 once it was chained into one command; that error is on the safe side.

`tbr.py gate --spent auto --turns T` now measures the spend, context, growth and output from the session log itself, so T is the only guessed input. In two of the four real full-mode runs, the step estimates the model wrote into its plan (30k to 80k) were 3 to 6 times below what the gate then measured for the same steps (191k to 382k). In the other two the plan figures were 100k to 300k, and the gate's were 0.75 to 2.5 times those. The skill now says to take plan estimates from `tbr.py estimate`.

With T known, the formula's accuracy is unchanged from earlier tests (run `python3 tests/estimate/evaluate.py`):

| Test | Raw tokens | Cost-weighted |
|---|---|---|
| Four steady sessions | within 3.2% | within 10.9% |
| Work changed mid-run, no adjustment | 36% low | 73% low |
| Same, with the planned reading given | 7% high | 1% low |
| One long conversation, five rolling forecasts | 10% mean error, 32% worst | worst forecast 3.8 to 6.6 times low, depending on the model's cache-read price |

The `high` figure covered raw tokens in every forecast. The weighted figure is much less predictable, which is why the skill gates weighted budgets step by step and holds a reserve.

Not tested: steps of dozens of requests.

## 3. Stopping and resuming: `tests/live/resume/`

All runs used one task: clean three regional sales CSV files, merge them, and write a summary, a top-10 list and monthly totals. A grader compared the outputs with the true figures. Raw session streams are in `resume/raw/`.

**A real measured stop and two scheduled resumes** (`stop-resume/`). A Sonnet session did step 1. The user's next message cut the budget to 390,000 tokens. The gate measured the session and refused the next step:

`STOP: spent 281,011 + next step (high) 264,105 = 545,116 > budget 390,000 - reserve 39,000 = 351,000`

The session sealed a handoff. `tbr.py schedule` printed an `at` command, the harness queued it, and the `at` service started `claude -p` with nobody attached. That session resumed from the handoff, did steps 2 and 3, hit the gate's STOP again on its own budget, and sealed a second handoff. A second scheduled run finished the task. The final outputs were graded correct, including a mid-task instruction (name the regions North, South and West; whole dollars) that only the first session ever saw. 25 files matched their checkpoint.

**Killed mid-step** (`kill-run1/`, `kill/`). A session was killed with SIGKILL the moment `out/merged.csv` appeared, before the step was logged done. The harness then cut the file to half its size (38,931 to 19,465 bytes) to stand in for a write cut off part-way. `tbr.py status` reported step 1 as started and not finished, and listed the file as possibly half-written. A fresh session redid the step and finished; both runs were graded correct.

**Unattended permissions** (`permissions.json`, run `python3 tests/live/permissions_live.py`). 30 one-command sessions ran with the flags `schedule` prints. 18 commands ran, 12 were refused, none hung; each session ended in 5.9 to 7.7 seconds.

- Ran: python3 (alone, chained, piped to head or tail, with a heredoc or a redirect), ls, wc, grep, mkdir, rm, cd, and cat into a file inside the folder.
- Refused: a command that sets a shell variable, bash, awk, git, curl, node, pip, chmod, `test $(...)`, and cat into a file outside the folder.
- python3 is allowed in full, so a Python command wrote a file outside the folder and ran a shell command. The flags prevent accidents; they are not a sandbox.

The first unattended resume lost 4 commands to these refusals (each set a shell variable; one also called bash). `schedule` now puts the rules in the resume prompt. After that the three later unattended sessions had 0, 1 and 0 refused commands.

Not tested: a real plan-limit error arriving in the middle of a step. The kill is the stand-in for it. A torn write was modelled by truncating the file, not caught in the act.

## 4. The counter against Claude Code's own totals: `tests/live/counter/`

Claude Code reports cumulative usage per model when a run ends. Each scenario below compares that with what `token_counter.py` reads from the session logs, column by column and per model. Run `python3 tests/live/counter_live.py <scenario>`.

| Scenario | Requests | Result |
|---|---|---|
| Long session | 32 | exact (34 log rows for 32 responses; the duplicates were merged) |
| Two subagents, 2 models | 8, of which 4 in subagents | exact per model |
| Five subagents, 3 models | 46, of which 41 in subagents | exact per model |
| Run, resumed, then forked | 9 over 2 session ids | exact per session; the fork is charged only its own 3 requests |
| Session with a compaction | 5 | exact after adding the compaction request, which Claude Code does not log as a row |

`all_sessions.py` then compared every finished session on this machine: 433 sessions, 1,629 requests, 41.5 million tokens. 430 matched exactly. 3 were short by one request each, a request Claude Code records only in its end-of-run totals; the counter adds it from there and then matches. None were over. 2 forked sessions were skipped because their totals include the parent's history.

One limit remains: for a session still running, a compaction request is in no log yet. `token_counter.py session` says so ("NOT included") instead of guessing.

Not tested: Claude Code versions other than 2.1.337. `selftest.py --live` is the check to run on a new version.

## 5. Model, effort and subagents: `tests/tier-round3/`, `tests/live/counter/subagents-many.json`

**Did the requested settings run?** In all 238 round-3 runs the effort recorded in the log equals the effort asked for. In a real session at low effort that started five subagents on three models, the counter attributed all 41 subagent requests to the right model. A Sonnet subagent of a Sonnet session ran at the session's low effort; Haiku and Opus subagents started without an effort ran at medium. So the skill now says to pass the effort on every subagent call.

**Are the stronger models needed?** Seven tasks, each a few requests long, were run at four settings. Run `python3 tests/tier-round3/summary.py`.

| | Haiku, low | Haiku, high | Sonnet, medium | Opus, high |
|---|---|---|---|---|
| Six tasks (multi-file context, a pipeline, two with a tempting shortcut) | 30 of 34 | 28 of 28 | 34 of 34 | 28 of 28 |
| Definition task | 2 of 11 | 4 of 10 | 7 of 11 | 10 of 10 |
| Definition task, with one sentence added | 8 of 8 | 8 of 8 | 8 of 8 | not run |
| List price per run, definition task | $0.003 | $0.003 | $0.043 | $0.099 |

The definition task asks for first-quarter revenue. A data dictionary beside the data says revenue is paid sales less refunds, with cancelled orders left out. Of the 19 wrong answers, 16 summed paid rows only, 1 summed every row, and 2 (both Sonnet) had the right rows but lost the cents to awk's default six-digit print.

The sentence was: "Before you compute anything, read whatever documentation sits beside the data or the configuration (README, data dictionary, schema, decision records) and use the definitions and rules it gives." It cost about one more request. For Haiku at low effort, 2 of 11 against 8 of 8 would arise by chance about 1 time in 1,400 (Fisher exact, p = 0.0007).

So on these tasks no step needed Opus. The cheaper models' errors came from not reading what defined the question, and an instruction fixed that at about 4% of the price. The skill's tier table is therefore a margin against errors nothing would catch, not a measured need, and the skill says so. The sentence is now a rule for every tier and every subagent brief.

An earlier wording of the skill sent "anything that depends on what a term means" to Opus. In light-mode run 2 that wording made one Haiku session switch to full mode and start an Opus subagent for a job Haiku did correctly in every other run (28 requests and $0.17 instead of about 10 requests and $0.014). The rule was replaced; in runs 3 and 4 all eight sessions stayed in light mode.

Not tested: tier D (Fable at xhigh), long design work, work where nothing written defines the term, and writing judged by a person.

## 6. What the checks prove

The scripts confirm that recorded files are unchanged and that the handoff agrees with the plan, the ledger and the recorded decisions. They cannot confirm that a step's result is right beyond the step's own check, or that free text in a handoff is true. That limit is real and the skill states it.

What was added and measured:

- `tbr.py seal` refuses a handoff that names a step as done when the ledger does not, leaves out a plan step, leaves a started step undescribed, ignores a recorded decision, or gives an unlabelled spend. The self-test plants 9 such omissions and all 9 are refused.
- A real Haiku session's first handoff was refused twice (`resume/raw/light-haiku-2-run2.jsonl`): once for eight empty sections, once because a started step had no state described. It fixed both and the third attempt sealed.
- A check written from a wrong reading of the task passes on a wrong result. The definition task above is the measured case: every wrong run was internally consistent. The skill's answer is the "read the documentation first" rule and putting the definition used into the step's evidence, not a stronger gate.

## 7. Light mode and what the procedure costs: `tests/live/resume/overhead.json`

Same task, all graded correct. Run `python3 tests/live/overhead.py`.

| How it was run (Sonnet, medium) | Sessions | Requests | Tokens | List price |
|---|---|---|---|---|
| Plainly, no skill (2 runs) | 1 | 3 | 81k | $0.066 |
| Light mode (8 runs) | 1 | 4 to 5 | 128k to 168k | $0.10 to $0.11 |
| Full mode, no stop | 1 | 13 | 474k | $0.22 |
| Full mode, killed mid-step and resumed (2 runs) | 2 | 11 and 18 | 349k and 598k | $0.22 and $0.27 |
| Full mode, two stops, two scheduled resumes | 3 | 32 | 1,357k | $0.53 |

On Haiku at low effort: plainly 4 requests and 116k tokens ($0.005); light mode 8 to 13 requests and 306k to 548k tokens ($0.012 to $0.016) in 7 runs. The eighth is the run that chose full mode, described in section 5.

Light mode was run four times, four sessions each, as the wording changed:

| Run | Change before it | Stayed in light mode | Reported a measured spend | Ran its one check |
|---|---|---|---|---|
| 1 | first version | 4 of 4 | 2 of 4 (both Haiku) | 4 of 4 |
| 2 | spend command named | 3 of 4 | 4 of 4 | 4 of 4 |
| 3 | routing rule replaced | 4 of 4 | 3 of 4 | 4 of 4 |
| 4 | `session --spent` added | 4 of 4 | 4 of 4 | 3 of 4 |

In run 3 a Sonnet session trimmed the report with `tail -3` and lost the spend line. `token_counter.py session --spent` now prints the spend alone, as the last line. In run 4 a Sonnet session skipped the check. The spend a session reports cannot include the reply that reports it (36k of 132k tokens in one run), so the line now says what one more request costs.

So the procedure is not free: on Sonnet, light mode costs 1.6 to 2.1 times a plain run in tokens, full mode about 6 times, and each stop and resume adds roughly a full run. The skill's section 0 gives these figures so a small job is not put through the full procedure.

## Earlier results, unchanged

**Routing a step to a tier: `tests/routing/`.** Round 1, 16 steps: Sonnet matched all 16; two Haiku runs matched 31 of 32. Round 2, 24 steps with tightened wording: three Haiku runs matched 72 of 72. These rounds used the tier definitions before section 5's change to rule C.

**Self-contained hard tasks: `tests/tier-round1/`, `tests/tier-round2/`.** 11 tasks with hidden tests (SemVer ordering, a strict duration parser, a bug fix with extra hidden defects, a Simpson's-paradox decision, two scheduling optimisations, a timezone log count, a logic puzzle, Python tracing, a weighted sum, and an expression evaluator checked on 426 cases). Haiku at low effort passed 22 of 22 in two runs, Haiku at high 11 of 11, Sonnet at medium 22 of 22, Opus at high 11 of 11.

**First end-to-end run: `tests/e2e/`, `tests/baselines/`, `tests/reference/`.** An archive from an earlier version of the skill, with a simulated budget stop. Section 3 replaces it.

**Subagent token figures.** A subagent's completion notice reports its final context size, not its spend: 40,967, 44,021 and 45,032 tokens after 0, 2 and 5 tool calls.

## Token counter against one real request: `selftest.py --live`

Run on 6 December 2026 on Claude Code 2.1.337. The check sent one real request on Haiku (session `ed23385b-eeec-4599-b236-61db90310141`; an earlier run that day, session `5f733095-1ed8-4398-93eb-0bd6ec1f8882`, also passed) and compared the counter's totals from the session log with the usage Claude Code reported.

| Field | Claude Code | Counter |
|---|---|---|
| input | 2 | 2 |
| cache_write | 8,492 | 8,492 |
| cache_read | 16,368 | 16,368 |
| output | 4 | 4 |

Result: **LIVE CHECK PASSED** (exit 0).

## What is still untested

- A real plan-limit error in the middle of a step, and a 5-hour window.
- The dollar value of one percent on any other account or plan, and usage of this account outside this machine.
- Steps of dozens of requests, tasks of hours, and context sizes near the model's limit.
- Tier D (Fable at xhigh), long design work, and person-judged writing.
- Claude Code versions other than 2.1.337, Windows and macOS (the scheduler commands for those were printed, not run), and the Claude apps.
- Haiku's separate price for prompts above 100K tokens is not modelled; no session here reached it.
