# Test results

Run on 6 December 2026 in a cloud workspace with Claude Code 2.1.337 signed in to a subscription account. Every figure below comes from a file in `tests/`, named in its section, and each section says how to recompute it. "Measured" means read from Claude Code's own logs or output, not typed in by a model.

## The seven gaps, in short

| # | Gap | Now measured | Still untested |
|---|---|---|---|
| 1 | Plan limits never read live; no figure for one percent | Real readings three ways; six measured points of the weekly window, worth $7 to $24 of list-price usage each (section 8) | A 5-hour window (this account reports none); other plans |
| 2 | The estimate rests on a guessed request count | The guess measured on 8 tasks; a gate that measures everything but the count | Steps of dozens of requests |
| 3 | Stop and resume used simulated numbers | A real measured stop, sealed handoffs, two scheduled `claude -p` resumes that ran and finished, a kill mid-step, 30 permission cases with no hang | A real plan-limit error in the middle of a step |
| 4 | Counter proven on one request | Exact on long, subagent, resumed, forked and compacted sessions, and on 430 of 433 real sessions (the other 3 exact after one documented addition) | Other Claude Code versions |
| 5 | Model tiers not shown necessary; effort and subagent model unconfirmed | Effort and subagent model confirmed from real logs; the one task kind that separated the models is fixed by one sentence in the prompt; Fable 5.2 right in 36 of 36 runs at every effort | Long design work |
| 6 | Checks prove files intact, not content right | The seal's cross-checks refused a real model's incomplete handoff twice; 38 of 38 planted bugs caught | Free text in a handoff cannot be checked by a script |
| 7 | Light mode untested | 16 real light-mode runs, all graded correct; overhead measured | Tasks other than the one used |

The tests changed the skill in several places. The main ones: per-model token weights and a dollar column (the flat weight was wrong for three of four models), rules added to the prompt of an unattended resume, a one-line measured spend report, and the routing rules (a "read the documentation first" sentence replaced a rule that sent definition-dependent work to Opus).

## Scripts: `skill/.../scripts/selftest.py`, `tests/mutation/`, `tests/scale/`

- 165 of 165 offline checks pass on Python 3.8.20, 3.9.25, 3.11.18, 3.12.3 and 3.13.18. The 14 newest cover other sources' running totals, whole-stretch points, hand-entered calibrations, the calibration model and its automatic use, per-session drill-down, characters per token and the mode question (section 9). The 30 before them, for the evaluator, the modes, the report, the standards, permissions and price learning drive a stand-in `claude` that answers like the real stream-json output. With the `zstandard` package installed, the compressed Codex log check also passes; without it, the self-test checks that such a log is reported as unread instead of silently dropped.
- 26 deliberate bugs were planted one at a time in copies of the scripts. The self-test caught all 26. The first 17 were caught on the first pass after two checks were added. Of the 9 new ones, 7 were caught the first time; the checks were then tightened for the 2 they missed, a point's certain usage starting at the earlier tick and a point spanning a window reset. Seven more cover the newest code: compaction attribution by model, another source's certain and unknown usage, an unchanged total not taken as zero usage, the learned correction, the points conversion and the mode explained once. Of the first six, 5 were caught the first time; the check was tightened for the one missed (certain usage from the snapshots inside a point), and then all 33 were caught. Three more cover the budget command (section 10): 2 were caught the first time, the check was tightened for the third (a percent budget gated in dollars, where the right reading must give GO), and then all 36 were caught; one more covers "use the estimate", and one the gate's task-relative spend, for 38. Run `python3 tests/mutation/mutate.py`.
- A synthetic log of 100,000 requests (120,000 rows, 4 models, 40 sessions) was totalled exactly, per model and per column, in 2 seconds. Run `python3 tests/scale/scale.py`.
- `selftest.py --live` sends one real request and compares the counter with Claude Code's own usage figures. It passed (see the end of this file).

## 1. Plan limits and what one percent is worth: `tests/live/limits/`

**Readings.** The plan reading was taken from real Claude Code three ways: the status line's real input (6 captured inputs in `statusline_real_input.jsonl`; the first of a session carries no limits, the rest do), `token_counter.py limits --probe` (one small Haiku request, `limits_probe.txt`), and `tbr.py schedule --at auto`, which took the reset time from the reading and printed `RESUME AT 2026-12-13T11:05` with a note that the window was only 12% used (`schedule_auto.txt`).

This account reports one window, the weekly one, in whole percents. A 5-hour window never appeared, so that path is covered only by the offline checks.

**One percent in dollars.** Every test run logged the plan reading (451 readings by the end, `plan_readings.jsonl`). The reading rose from 9% to 14%, which gives four full one-percent intervals. For each, `per_percent.py` adds up every request this machine logged between the two ticks. The range is "requests certainly inside" to "requests possibly inside".

| Interval | Minutes | List price | Weighted tokens | Raw tokens |
|---|---|---|---|---|
| 10% to 11% | 13.6 | $6.81 to $7.06 | 1.76M to 1.87M | 8.5M to 9.2M |
| 11% to 12% | 12.4 | $12.27 to $12.64 | 6.93M to 7.06M | 24.1M to 24.9M |
| 12% to 13% | 15.5 | $11.45 to $11.61 | 2.59M to 2.64M | 23.0M to 23.3M |
| 13% to 14% | 14.8 | $10.20 | 4.22M | 23.4M |

These figures include two compaction requests on Fable that Claude Code had not yet logged when the intervals were first measured; the counter now adds them from Claude Code's own totals (11% to 12% was $11.52 to $11.89 without them, 13% to 14% $9.46).

So one percent of this account's weekly window was $7 to $12.6 of list-price usage in these four intervals. Section 8 adds three more points, one of them $24, and shows why a single dollar figure per point does not hold: what a point is worth depends on the work. Two more things limit these figures:

- Usage of the same account outside this machine counts toward the percent and is invisible here. If there was any, the true figure per percent is higher.
- One account on one day. Another plan will differ.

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

**Fable 5.2** (`results3_fable.json`). Fable ran three of the tasks (the definition task, the tempting-shortcut task and a multi-file context task), without the sentence, at low, medium, high and xhigh effort, three runs each:

| | Fable, low | Fable, medium | Fable, high | Fable, xhigh |
|---|---|---|---|---|
| All three tasks | 9 of 9 | 9 of 9 | 9 of 9 | 9 of 9 |
| Definition task | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
| List price per run | $0.234 | $0.234 | $0.200 | $0.216 |
| Requests per run | 3.3 | 3.4 | 3.3 | 3.4 |

On the definition task without the sentence, Fable at any effort (12 of 12) did better than Haiku at low effort (2 of 11, p = 0.0001), Haiku at high (4 of 10, p = 0.003) and Sonnet at medium (7 of 11, p = 0.04), and the same as Opus at high (10 of 10). On these short tasks the effort level changed neither the score nor the price: xhigh cost no more than low. All 36 runs logged the effort asked for, xhigh included. A Fable run cost about twice an Opus run and about 70 times a Haiku run. Since Haiku at low effort with the sentence also scored 8 of 8, Fable's place stays tier D: high-stakes work nothing later checks, not routine work.

Not tested: long design work, work where nothing written defines the term, and writing judged by a person.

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

## 8. The baseline evaluator on a live account: `tests/live/evaluator/`

Run on the same day and account, with `evaluator.py`. The account was labelled `ultra` (corrected: it was account A, the plan before Pro, plan unknown; it had no 5-hour window, while the real Ultra of 8 Dec did (corrected 2026-12-11 per updates in repo/Update 1b corrections.md item 2; log: Update 3)); nothing on the computer says which plan an account is on (`claude auth status` gives the sign-in method and provider only), so the label is the user's. `ultra-cloud-2026-12/` holds the exported data (numbers only: no prompts, IDs or e-mail), and the `*_output.txt` files hold what the commands printed.

**The account** (`account_output.txt`). One window, `seven_day`, status allowed, extra usage (overage) rejected and not in use. Haiku 5.5, Sonnet 5.5, Opus 5.5 and Fable 5.2 each reported a 1,000,000-token context window and a 128,000-token output limit per request; the alias `fable` ran `claude-fable-5-2`, and `--effort xhigh` was accepted and logged. Claude Code keeps its logs 30 days unless `cleanupPeriodDays` says otherwise.

**Prices learned from Claude Code's own cost figures.** `token_counter.py rates` fits each model's price per million input tokens and its cache-read weight to the cost Claude Code recorded for every finished session: Haiku 306 sessions, Sonnet 606, Opus 65, Fable 56. All four fits equal the built-in table exactly. The self-test checks that a model missing from the table is learned (price 3, read weight 0.08 recovered exactly) and that a changed price is flagged.

**Calibration** (`calibrate_output.txt`). `evaluator.py calibrate --points 1 --model sonnet --effort low --workload agentic --workers 8` ran 477 small agentic tasks (write three notes, count words with python3, write a report) in 6.5 minutes. The weekly reading went from 19% to 21%; the full point from the 20% tick to the 21% tick was measured:

| Point | Minutes | List price | Weighted tokens | Raw tokens | Requests | Calibration's own share |
|---|---|---|---|---|---|---|
| 20% to 21% | 4.5 | $23.85 to $23.98 | 11.53M to 11.59M | 33.5M to 33.7M | 1,118 to 1,125 | 334 tasks, $22.29 of the $23.85 (93%) |

The other 7% was this session's own work, also in the log. At that rate the whole weekly window is about $2,400 of Sonnet low-effort agentic work at list price, about 3.4 billion raw tokens.

**Six measured points, and why one dollar figure does not fit them.** The four from section 1, the calibration, and one measured during the benchmark runs (`percent_output.txt`; recomputed in section 9, `percent_recomputed_output.txt`):

| Point | List price | What ran (list price by model) |
|---|---|---|
| 10% to 11% | $6.81 to $7.06 | Fable $6.41, Sonnet $0.32, Haiku $0.08 |
| 11% to 12% | $12.27 to $12.64 | Fable $5.88, Opus $3.27, Sonnet $2.72, Haiku $0.40 |
| 12% to 13% | $11.45 to $11.61 | Fable $8.88, Opus $1.38, Sonnet $1.13, Haiku $0.06 |
| 13% to 14% | $10.20 | Fable $8.39, Sonnet $1.55, Haiku $0.24 |
| 20% to 21% | $23.85 to $23.98 | Sonnet $22.26, Opus $1.59 |
| 21% to 22% | $15.98 to $16.38 | Fable $11.34, Opus $3.32, Sonnet $1.26, Haiku $0.06 |

No single dollars-per-point rate fits all of these, even per model. If the whole 10% to 11% point were its Fable usage, the Fable usage inside 21% to 22% alone would be 1.8 points. Two explanations fit, and these data cannot separate them:

- The plan may weigh models or token kinds differently from list price.
- Usage of the account elsewhere may have moved the reading. There is direct evidence of such usage: between 17:51 and 18:31 the reading went from 14% to 19% while this machine logged $8.65 of usage, or $1.73 a point, against $7 to $24 a point everywhere else. Any such usage makes a measured point look cheaper than it is, so every figure here is a lower bound.

So `evaluator.py` records the workload, model and effort with every calibration, and `compare --by plan` keeps them apart. To learn how a plan weighs each model, calibrate once per model while the account is otherwise idle. That was not done here; it would cost about 2 points per model.

A plan-percent budget therefore still has to be gated in dollars or tokens, from a calibration that matches the work.

**Benchmark** (`bench_output.txt`). `evaluator.py bench --models haiku,sonnet,opus,fable --efforts low,high --repeat 2` ran the four fixed tasks (suite v1) 64 times. Medians per run:

| Task | Haiku low / high | Sonnet low / high | Opus low / high | Fable low / high |
|---|---|---|---|---|
| csv-merge, passed | 2/2, 2/2 | 2/2, 2/2 | 2/2, 2/2 | 2/2, 2/2 |
| csv-merge, $ | 0.0058 / 0.0077 | 0.078 / 0.083 | 0.130 / 0.222 | 0.268 / 0.360 |
| definition, passed | 1/2, 2/2 | 1/2, 2/2 | 2/2, 2/2 | 2/2, 2/2 |
| definition, $ | 0.0049 / 0.0046 | 0.078 / 0.061 | 0.111 / 0.108 | 0.245 / 0.199 |
| bugfix, passed | 2/2, 2/2 | 2/2, 2/2 | 2/2, 2/2 | 2/2, 2/2 |
| bugfix, $ | 0.0038 / 0.0044 | 0.053 / 0.058 | 0.126 / 0.119 | 0.279 / 0.254 |
| explain, passed | 2/2, 2/2 | 2/2, 2/2 | 2/2, 2/2 | 2/2, 2/2 |
| explain, $ | 0.0005 / 0.0005 | 0.013 / 0.010 | 0.027 / 0.022 | 0.044 / 0.039 |

The only failures were on the definition task at low effort (Haiku and Sonnet, one of two runs each), the same weakness as in section 5. All 64 runs logged the effort asked for. These runs are the baseline: the same command next month, then `evaluator.py compare`, shows whether any task's token cost changed. The test is a permutation test on means (p < 0.05) plus a change of at least 10% in the median. A first version tested medians; with four runs a period that could never reach p < 0.05, even when every run of one month cost more than every run of the other. The self-test caught this before any real comparison was made.

**Permission rules for Make It Go** (`tests/live/permission_rules_live.py`, `permission_rules.json`). Three small Haiku runs of `claude -p`, given no other permission, tested the rules `tbr.py permissions` writes (`Bash(python3 <skill>/scripts/tbr.py *)` and the same for the other two scripts):

- Passed with `--allowedTools`, the command ran with 0 denials.
- Passed in a settings file with `--settings`, it also ran with 0 denials.
- With the same settings, `python3 -c "print(6*7)"` was refused.

So the rules open the skill's scripts and nothing else. `tbr.py permissions --apply --project` writes them to a project's `.claude/settings.json`. This cloud workspace does not read project settings files, so that path was checked offline only (merge, backup, no duplicates), not live.

**After-task report.** `tbr.py report` was tried on a real two-step task here. The self-test checks its arithmetic on a fixed record: each step's actual spend is the session's spend at `log` minus its spend at `gate`, the mean estimate error is computed from those, and the report is filed in history.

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

## 9. Another session on the account, calibration while sessions run, and the Claude apps

**A second session was spending on the same account throughout.** A cloud session on Opus 5.5 at max effort, started on 4 December from the Android app on another repository, was running the whole time these measurements were taken. Its record (read with the session tools; recorded with `evaluator.py external add --source opus-max-session --json -`) showed $744.05 of list-price usage since it started: 10.3M output tokens, 1.97 billion cache reads and 32.2M cache writes. None of that is in this machine's logs, and it moves the same weekly reading. It explains part of the earlier puzzle in section 8 (points that do not fit one rate, and 14% to 19% at $1.73 a point), though not all of it.

What it means for the figures:

- **Every per-point figure in sections 1 and 8 is a lower bound.** `percent` now marks each one "NOT COVERED: opus-max-session had no running totals around this stretch".
- Its usage inside each point cannot be recovered: the session's total is only known when it is read, and it changes only at the end of its turns. Over its whole life it averaged $14.43 an hour. If it ran at that average during the points, each would gain $1 to $4 (10% to 11% would be about $10, not $7). That is an illustration only; its real rate during those minutes is unknown.
- The fix for the future is built in: snapshot the other source at its turn ends with `external add`, keep plan readings frequent (here a probe every 30 seconds), and run `percent --whole --save`. A point bracketed by snapshots then has the other usage added, with the same certain-to-possible range as local usage. Its precision is limited by how often the other source's total updates.
- When this was written the other session's total had not changed since 19:17:24 UTC (it was in one long turn), so no corrected point exists yet.
- **A record's update time is not the time of its totals.** At 19:48:28 the session's record showed a new `updated_at` (its task summary had changed) but the same $744.05. Taking that as a snapshot would have claimed $0 of usage for 31 minutes of a session that was visibly working. `external add` now refuses a later snapshot whose totals have not moved, unless `--idle` says the source really was idle.

**One fix to the counter's attribution.** When a session switches model, Claude Code's compaction requests are not logged separately; their cost is the gap between the session's recorded cost and its logged rows. That gap was spread over all of the session's compactions, which put some Fable cost into a stretch where only Sonnet and Opus ran. Each model's gap now goes only to compactions whose preceding main-thread request was that model. Recomputed points:

| Point | Before | Now |
|---|---|---|
| 11% to 12% | $12.27 to $12.64 | $12.25 to $12.61 |
| 13% to 14% | $10.20 | $10.18 |
| 20% to 21% | $23.85 to $23.98 | $25.75 to $25.88 (Opus compaction $3.49 now inside it) |

**Per-model fit.** A non-negative least-squares fit of the six points' usage by model gives Fable $10.59, Haiku $1.11 and Sonnet $23.53 a point, with Opus not separable, but misfits by up to 31% of a point, so `evaluator.py model` marks it "does not fit" and the gate uses the lowest measured figure instead. The median is $12.17 a point, range $6.81 to $25.12 (all lower bounds).

**Calibration while a session is running** (`evaluator.py sessions`). It splits the usage since any time by session and gives each its share of the plan points moved; for one session it gives spend per hour and the time until `stop_at_plan_pct`. The self-test checks it on a fixed log (a session with 97.6% of the usage gets 97.6% of the points).

**Automatic updates.** `calibration_model.json` is rebuilt after every measurement and read by `tbr.py gate --unit points` and `tbr.py estimate`. The self-test checks the gate conversion ($2.50 a point: a 4-point budget is $10; $7 spent plus a $1.50 step is GO, $8.50 plus $1 is STOP) and the learned correction (measured twice the estimate on 3 steps: the next estimate is 40,000 instead of 20,000, and 20,000 with `--no-learned`). Uncorrected estimates are stored, so the correction does not feed on itself.

**Characters per token** (`token_counter.py textrate`), from 133 replies with text and no tool calls: 2.78 overall; Haiku 2.81, Sonnet 2.69, Opus 2.58, Fable 3.11. Thinking counts as output but is not in the reply text, so these give a high (safe) token estimate from text length. 2.78 was built in for where there are no logs. Corrected: that is the reply (output) rate; input text is about 2.2 characters a token (MEASURED on 47 samples, JSON 2.02, prose 2.68), so `tbr.py estimate --context-chars` and `handover.py` now use 2.2 (corrected 2026-12-11 per updates in repo/Update 1b corrections.md item 10; log: Update 3). For text a model reads, see section 14: the kind of text matters far more than the model.

**The mode question.** `tbr.py mode` prints the full explanation of both modes the first time and a one-line question afterwards; a saved default (`tbr.py mode go`, user-wide or `--project`) is used without asking. The self-test checks all three states and `--clear`.

**The Claude apps.** The skill could not be uploaded from this environment, and the apps' menus were not checked. What was checked:

- The copy of the skill on this account's Claude apps (synced into this container) was an early version: SKILL.md alone, 11 KB, with none of the scripts. It needs the current `dist/token-budget-runner.skill` uploaded in its place.
- The package passes the skill validator (`quick_validate.py`: "Skill is valid!").
- `tests/apps/apps_sim.py` unzips the package into an empty folder with an empty home, no `claude` command and only Python on the path, and runs what the skill tells Claude to run there: the self-test, the mode question, init, estimates from characters and from explain-usage snapshots, gate in tokens and in points, check, log, a manual plan reading, a hand-entered calibration, the model, textrate, platforms, account, sessions, report and complete. All 21 steps pass (`apps_sim.json`).
- Saved files do not last between conversations in the apps, so the default mode belongs in project instructions or memory; SKILL.md tells Claude to use it from there.

**Self-test.** 165 checks, all passing on Python 3.8, 3.9, 3.11, 3.12 and 3.13; 38 of 38 planted bugs caught (section 10 adds 12 checks and 5 bugs).

## 11. Every current model at every effort: `tests/eval-mass/`

Run on 6 December 2026 with `evaluate.py run --models current --efforts all --reps 1` on both task suites (6 tasks in `tests/tier-round1`, 5 in `tests/tier-round2`), each call made with `claude -p` and tools off. 40 runs: Haiku 5.5, Sonnet 5.5, Opus 5.5 and Fable 5.2, each at low, medium, high, xhigh and max. Costs are the list price Claude Code reported, not plan usage. A pilot of older models (`$TBR_HOME/evals/pilot-*`, 12 runs of Sonnet 4.6, Opus 4.6 and Fable 5.2 at low and max) came first and is not in the table below.

| Result | Number |
|---|---|
| Runs that passed every task | 35 of 40 |
| Runs that missed one task | 5 (Haiku low, medium and xhigh; Opus 5.5 low and high), with no pattern by model or effort |
| Cost of max effort against low effort, same model | about 5 to 10 times |
| Cost of Fable 5.2 against Haiku 5.5, same effort | about 25 to 50 times |
| Fable 5.2 at max, one pass over a suite | about $0.88 and $1.78 (3 to 7 minutes); Haiku 5.5 at low about $0.003 and $0.007 |

What this shows: on these self-contained tasks, no model or effort was significantly better, so the cheapest setting that passed is the sensible default and the higher tiers are a margin, not a measured need. What it does not show: one run per setting and 11 tasks cannot separate close results (95% ranges run from about 44% to 100%), and long, ambiguous, large-context and person-judged work was not tested. The defaults, with the full table, are in `skill/token-budget-runner/defaults/routing.json`; `evaluate.py route` reads them, and `evaluate.py run` with `--reps` or a `--task` of your own firms them up. The first pilot also found that Sonnet 4.6 at max effort can run past 15 minutes on a hard suite (one run timed out at 900 s), so the per-run timeout is now 25 minutes.

**Final results, all 14 models (added 7 December 2026).** The run was widened from the 4 current models to all 14 models at each model's supported efforts: 124 runs, one per setting and suite. One run (Sonnet 4.6 at max, tier 2) hit the 1,500 second limit and is recorded as an error, so 123 results count. Total list price $43.42 and 336 minutes of model time, against an estimate of $37.71 and 349 minutes.

| Result | Number |
|---|---|
| Runs that passed every task | 91 of 123 |
| 5.x models (Haiku, Sonnet, Opus 5 and 5.5, Fable 5, 5.1, 5.2) | 535 of 550 tasks (97%) |
| Older models (Haiku 4.5, Sonnet 4.6, Opus 4.5 and 4.6) | 108 of 127 tasks (85%); the difference is significant, Fisher exact p < 0.001 (indicative, because tasks inside a run are not independent) |
| Sonnet 5.5, Fable 5.2 | 55 of 55 tasks each across every effort run |
| Haiku 5.5, Opus 5.5, Opus 5 | 52, 53 and 53 of 55 |
| Low effort against xhigh and max together (5.x models) | 104 of 110 against 217 of 220: not significant, p = 0.065 |
| Mean cost of one pass over a suite | Haiku 5.5 $0.011, Sonnet 5.5 $0.112, Opus 5.5 $0.227, Fable 5.2 $0.476 |

So: move to a 5.x model before worrying about effort, and Sonnet 5.5 at medium is the measured default. What the suite cannot do is tell the 5.x models apart, because nearly all of them pass nearly everything. That is why the next suite is harder and has 3 repeats (`work/harder-evals`).

## 10. Using the skill on its own next change

The skill was installed from this repository and used to run the next change (charts), in Interactive mode, which the user then saved as this project's default. It found two faults before any work started:

- `tbr.py estimate --from claude --output 2500` crashed: a given `--output` or `--growth` was printed before it was converted from text. Fixed, with a self-test check.
- The budget question had no help behind it. The user asked what it meant; the explanation given then is now what `tbr.py budget` prints, with the account's live figures: the plan reading, and the lowest measured dollars per point. Any amount in any unit is accepted (3%, $20, 500k tokens). It is converted into the other two units (labelled ESTIMATED) and saved for the task, and `tbr.py gate` uses it when `--budget` is left out. Writing the self-test turned up a third fault before release: a 4% task budget gated with `--unit usd` was read as $4. The gate now uses the dollar conversion, or refuses another unit.

One more fault turned up when the skill was loaded for real: Claude Code replaces `$0`, `$1` and so on in SKILL.md with the words typed after the skill's name, so "$0.004" read "Next.004" (the next change's first word) and later "load.004", and `'$20'` could be garbled by a longer request. SKILL.md now has no dollar sign before a digit (cents and "20 usd" instead), and a self-test check keeps it that way (it fails when a `$20` is put back). The user then asked for an option to use the normal amount a task runs to: `tbr.py budget estimate` sets the plan's high total plus the reserve, so the plan fits exactly (for the charts plan, $16.00 high, that is $17.78); before a plan exists, the median measured cost of past tasks. 11 self-test checks and 4 planted bugs cover these (37 of 37 caught).

Then the user said go, with the estimate as the budget ($17.78), and the gate stopped step 1. Two more faults showed up there:

- The gate's `--spent auto` counted the whole session ($74.80), not the task. A task begun partway through a session now counts only what the session spent after the task's init (here $8.09, all of it the budget-question changes made after the plan); `--whole-session` keeps the old reading. A self-test check and a planted bug cover it.
- The handoff template in SKILL.md put each section's text beside its heading; `seal` reads the text under the heading and refused it. The template now shows the text under each heading.

The gate was then right to stop: $8.09 spent plus step 1's high estimate, $9.56 at the session's 334,000-token context, is more than the $16 usable. The handoff was sealed for a fresh session, where the remaining plan is priced at $10.46 expected and $20.93 high, against $13.54 and $27.07 here. The apps simulation gained 3 steps (24 of 24 pass).

## 12. What the measurements say, and what the skill now does with them

Measured on one account on 2026-12-07 (account A, the plan before Pro, not Ultra: Update 1b corrections item 2; list-price dollars; weekly readings are whole percents). The same figures ship in `skill/token-budget-runner/defaults/measured.json` and `run-costs.json`.

| Measurement | Result | n | Changed in the skill |
|---|---|---|---|
| What one weekly point is worth | $6.4 to $12.6 of list-price usage (one earlier point $24). Corrected: on that account (account A) at least $18.1, as these readings missed the Compiler sessions' spend in the same week; the skill keeps $6.4 as the safe gate figure (corrected 2026-12-11 per updates in repo/Update 1b corrections.md item 3; log: Update 3). The 14-model evaluation gave at most $6.4 per point because other sessions were busy at the same time | 5 | With no `/usage` reading, dollars show as a weekly-% range labelled ESTIMATED (`units.py`); one real reading replaces it |
| Weekly reading, 00:27 to about 01:20 UTC | 37% to 41%: +4 points (3 to 5 after rounding), against a prediction of 2 to 4 | 1 | Plan % is only trusted for changes of 5 points or more; `report.py gaps` says so |
| Evaluation cost estimate | $37.71 estimated, $43.42 actual over all 124 runs: about 15% too low (an earlier subset was about 20% too high) | 124 runs | No automatic correction, because the direction changed; gates use the high figure |
| Evaluation time estimate | 349 minutes estimated, 336 actual: about 4% too high | 124 runs | None yet; quote as a range |
| Cost of each model and effort | A measured median cost and time for every setting run | 123 runs, 1 each | `evaluate.py estimate` starts from `run-costs.json` instead of a rough guess; `evaluate.py priors --write` refreshes it |
| Max effort | 5 to 10 times the cost of Low; no accuracy gain on these easy suites. Corrected: the gain depends on the task, as max raised the hard-ladder horizons (3 of 20, then 7 of 12) but lost baseline passes to timeouts and output-limit stops (corrected 2026-12-11 per updates in repo/Update 1b corrections.md item 11; log: Update 3) | 1 per setting | `prefs.py set x.eval.exclude_efforts max` leaves it out of every `--efforts all` run; naming it still runs it |
| Accuracy | Almost everything passes; about 74% of runs were perfect. At 6 of 6 the 95% range is 61% to 100% | 1 per setting | Routing changes still need `stats.py compare` p < 0.05 with n >= 5 per side |
| Helpers' models | Subagent logs record the model and effort of every helper request (mostly Sonnet 5.5 medium, one Opus 5.5 high) | 10 logs | The skill checks them with `get_session` or `token_counter.py --by model` |
| A long session costs more per request | A session at 183k tokens per request cost about twice a fresh one over 15 more requests (ESTIMATED) | 1 | `handover.py check` suggests a fresh session only for a real saving |

What these numbers are not: a law. They come from one account and mostly one run per setting. A plan point on another plan may be worth a different amount, so the first `/usage` reading you give overrides the prior. The next step is a harder suite with 3 repeats (`work/harder-evals`), because the current tests are too easy to separate the models. A first pilot of that suite (section 13) found it still easy for Haiku 5.5 low and Sonnet 5.5 medium, apart from one corpus task.

## 13. Harder suites, pilot: what the first measurements say

Measured on one account on 2026-12-07 (list-price dollars). Two new suites: `tests/tier3-hard` (12 tasks, no tools, one answers file: invoices, login windows, stock, dates, counting, a corpus of tickets, constrained writing) and `tests/tier3-tools` (4 tasks with file tools: a binary codec, a 9-bug package, a scheduler, meter-export quarantine). Every task is graded by hidden cases; a task counts as passed only at 100%. Five checks (reference passes, each wrong variant fails exactly its own task, robustness, determinism, two-way keys) run in `check3.py` before any model is used.

| Suite | Setting | Runs | Task results passed | Cost per run |
|---|---|---|---|---|
| tier3 | Haiku 5.5 low | 4 | 9 to 11 of 12 per run; C3 failed in all 4, C2 in 1 | about $0.05 |
| tier3 | Sonnet 5.5 medium | 2 | 11 and 12 of 12 | about $0.9 |
| tier3tools | Haiku 5.5 low | 4 | 16 of 16 | about $0.10 |
| tier3tools | Sonnet 5.5 medium | 2 | 8 of 8 | about $0.6 |
| tier3tools, harder build | Haiku 5.5 low | 8 | 31 of 32 (E1 7 of 8) | about $0.40 |

What we learned:

- The builders' solve-rate estimates were wrong by a wide margin: Haiku low was estimated at 0 to 25% and passed 75 to 100% of nearly every task. Estimates of difficulty without a model run are not a measurement; treat them as ESTIMATED and test with a cheap Haiku probe first.
- What separates the models: exact aggregation over a large text (the ticket-corpus join, C3; Haiku 0 of 4, Sonnet 2 of 2). What does not: rules and traps stated in a README, and tasks where the model can write its own tests, fuzzers and timing scripts and check itself. With tools, the model's own probe scripts make discovery tasks easy.
- Cost rises with the harder tool build (about 4 times per run for Haiku) without lowering the pass rate.
- Sample sizes are 2 to 8 runs per setting: indicative only. Routing is unchanged (`defaults/routing.json` records the pilot).
- Integrity: tool-run audits flagged no hidden-material access; the warnings were only absolute paths to the model's own scratch files.

Next: tune against measured Haiku failures (a cheap probe per candidate task, not builder estimates), and either remove the self-check loop from the tool suite or keep it as an easy tier. The full model x effort run on these suites has not been run.

## 14. Pricing and token counts checked against real sessions (10 Dec 2026)

Real `claude -p` sessions (Claude Code 2.1.345); the counter's price for each one set against the cost Claude Code itself recorded for it (`costUSD`, list prices). Scripts and raw output were kept outside the repo; about $2.90 of usage in all (138 runs).

| Case | What ran | Counter | Claude Code |
|---|---|---|---|
| Fast mode, Opus 5.5 | 1 request, `speed: "fast"` logged | $0.0336996 | $0.0336996 |
| Fast mode, Fable 5.2 | 1 request | $0.1311360 | $0.1311360 |
| Web search, Haiku 5.5 | 1 search | $0.0128257 | $0.0128257 |
| Haiku 5.5, prompts over 100,000 tokens | 2 requests of about 139,000 | $0.1439814 | $0.1439815 |
| The same session after `/compact` | the compaction request is in no log row | $0.2353183 | $0.2353183 |
| Advisor: Sonnet 5.5 with an Opus 5.5 advisor | 1 response, 2 models | $0.0125156 + $0.0293960 | $0.0125156 + $0.0293960 |

- **Web search found a gap, now fixed.** Claude Code runs WebSearch as a request of its own that is in no log row; before the fix the counter was exactly $0.01 short per search. It now takes the search count (and thinking tokens) from Claude Code's own totals.
- **Advisor.** The advisor's tokens are only in `usage.iterations` (an `advisor_message` entry naming its model), not in the response's top-level usage, so without the split they would be missed.
- **Refusal fallback.** Per the docs every iteration entry names its model, the top-level usage covers only the model that answered, and a refusal before any output is billed only in the bio, frontier_llm and reasoning_extraction categories. The counter now charges $0 (tokens kept) for one in any other category, and prices one with no category logged as billed, saying so.
- **`count --exact`.** The real `anthropic` package (2.20.0) posts to `/v1/messages/count_tokens` with the model and the text as one user message; the counter now takes off the few tokens of message framing by also counting one character.

**Tokens of text a model reads.** Each sample was sent as one prompt, minus a run without it. Haiku 5.5, Sonnet 5.5, Opus 5.5, Fable 5.2 and Opus 4.8 counted every sample identically; Haiku 4.5 and Sonnet 4.6 counted identically to each other and needed 11 to 28% fewer tokens. On 47 samples (15 code, 8 JSON, 10 prose, 14 command output), characters per token on the current tokenizer:

| Kind | Pooled | 10th-90th percentile | Leave-one-out mean error |
|---|---|---|---|
| JSON | 2.02 | 1.95-2.05 | 3.4% |
| Prose | 2.68 | 2.23-2.85 | 8.4% |
| Code | 2.38 | 1.62-2.84 | 14.9% |
| Command output | 1.95 | 1.56-2.73 | 19.2% |

Paths, `ls` listings and lookup tables split into short tokens, which is most of the spread. Judging the kind from the content gave 10.8% mean error against 11.8% from the file type and about 17% for one rate for everything (roughly the old 2.25 built-in). A fit on character classes did worse (18% leave-one-out) and was dropped. On three files of this repo `count` was 7.0%, 3.4% and 3.8% high. Claude Code's Read tool adds 1.88 tokens per line plus 128 per read (within 2.5% on four files).

## 15. Hardest suites (tier4 ladders and tier4tools): what the measurements say

Measured on one account on 2026-12-10 and 11 (list-price dollars). Design and binding protocol: `work/hardest-evals/design/BUILD-SPEC.md` (sections 1 to 3, 8, 10 and 11). Probe records: `work/hardest-evals/probes/`. Every figure is labelled MEASURED or ESTIMATED.

### What was built

- `tier4` (`tests/tier4-ladder/`, no tools): ten ladder families. TRACE runs a program by hand. COUNT counts strings that avoid forbidden blocks. SLIDE solves a 3x3 sliding puzzle in the optimal number of moves. ORDER finds the one race statement to remove. LOGIC solves a zebra grid. INDUCE finds a hidden list rule from examples. JOIN totals a warehouse log with time zones, VOIDs and a cutoff. SPEC writes code from numbered rules. UNLOCK finds an input that passes a chain of checks in a function. GAME finds the winning move in a heaps game.
- One model call per task. Each instance is seeded from (epoch, family, level, rep), so every model gets the same new instances. The level sets only the size, never the wording. Each family has an independent solver written only from the prompt text, and `check4.py` must report 0 failed before any probe (it did: ten families, C0 to C9).
- Ladder level = family level + offset (`ladder.py`): TRACE +2, COUNT +4, SLIDE +3, ORDER +4, LOGIC +7, INDUCE +18, JOIN +2, SPEC +4, UNLOCK +1, GAME +6. The offsets come from Haiku 5.5 low probes only, placed so that Haiku low breaks near ladder level 3 to 5. Levels above 8 are used only for instances that passed the family selfcheck and the independent solver.
- INDUCE second regime: Haiku 5.5 low passed every first-regime level, so family levels 12 to 29 add 20 operations whose effect depends on position, a condition or neighbours. Levels 1 to 11 are byte-identical. The independent solver confirmed uniqueness and minimality on all 87 instances of levels 1 to 29.
- `tier4tools` (`tests/tier4-tools/`, with file tools and python3): four certificate families of six levels in one work folder, 24 tasks: P1 SUBSET (pick numbers that sum to a target), P2 PACK (tile a box with given rectangles), P3 FACTOR (factor a semiprime), P4 LATIN (complete a Latin square). Each level has a planted solution and a `check.py` the model may run. Some top levels are headroom: the reference solver does not solve P2 L5, P2 L6 or P4 L6 in 300 s.

### Protocol (first and second chain)

`tests/tier4-ladder/chain4.py` runs eight settings, cheapest first: Haiku 5.5 low (2 reps), Haiku 5.5 max, Sonnet 5.5 medium (2 reps), Opus 5.5 high, Sonnet 5.5 max, Fable 5.2 high, Opus 5.5 max, Fable 5.2 max (1 rep each where not stated).

- Start: a base setting starts each family a little below the weaker base setting's horizon (2 levels of overlap for Sonnet medium and Opus high, 1 for Fable high). A Max setting starts at the first level the same model failed at its base effort.
- Stop: after 2 failed levels in a row for Haiku low, after 1 for every other setting.
- Time: 1200 s per call for every setting. A timeout is a failed task and is reported apart from a wrong answer.
- Horizon: the highest level L where at least half the reps pass at every level 1 to L. Levels below a setting's start are "assumed" passed, never measured. A family whose top level a weaker setting passed is not run again for stronger settings; they are "assumed" to pass it.
- Money: a per-call ceiling (ESTIMATED: the MEASURED 90th-percentile tokens per second x 1200 s x output price, $0.18 Haiku, $2.58 Sonnet, $3.60 Opus, $6.48 Fable), a cap per stage and one budget for the chain. A timed-out call reports no cost, so it is charged at the ceiling and labelled ESTIMATED.

### First chain: seven families (MEASURED)

`chain4.py report --out work/hardest-evals/probes/chain --families trace,count,slide,order,logic,join,spec`. 198 calls in these seven families (214 with the 16 first-regime INDUCE calls). Reps per level: 2 for Haiku low and Sonnet medium, 1 for every other setting. `a` = assumed from a weaker setting.

| Family | Haiku low | Haiku max | Sonnet medium | Opus high | Sonnet max | Fable high | Opus max | Fable max | Top tried |
|---|---|---|---|---|---|---|---|---|---|
| TRACE | L6 | L6 | L4 | L8 | L6 | L9 | L8 | L9 | L11 |
| COUNT | L4 | L4 | L5 | L5 | L5 | L5 | L5 | L5 | L12 |
| SLIDE | L4 | L4 | L5 | L5 | L5 | L6 | L5 | L8 | L8 |
| ORDER | L4 | L6 | L10 | L11 | L10 | L12 | L11 | L12a | L12 |
| LOGIC | L6 | L6 | L8 | L8a | L8a | L8a | L8a | L8a | L8 |
| JOIN | L2 | L2 | L5 | L6 | L5 | L7 | L6 | L7 | L8 |
| SPEC | L9 | L9a | L9a | L9a | L9a | L9a | L9a | L9a | L9 |

Max effort, from the report (MEASURED, one instance per family):

- Haiku max raised the horizon in 1 of 6 families run (ORDER, L4 to L6).
- Sonnet max raised the horizon in 1 of 5 families run (TRACE, L4 to L6).
- Opus max raised the horizon in 0 of 5 families run.
- Fable max raised the horizon in 1 of 4 families run (SLIDE, L6 to L8).
- Pooled: 3 of 20 family runs.

Calls, timeouts and spend by setting (spend over all 214 calls of `probes/chain`; Haiku low's line includes the 16 first-regime INDUCE calls, $0.35):

| Setting | Calls (7 families) | Timed out | Spend MEASURED | Timed-out calls, ESTIMATED |
|---|---|---|---|---|
| Haiku 5.5 low | 93 | 3 | $2.82 | $0.54 |
| Haiku 5.5 max | 8 | 6 | $0.30 | $1.08 |
| Sonnet 5.5 medium | 50 | 4 | $21.61 | $10.32 |
| Opus 5.5 high | 19 | 4 | $15.24 | $14.40 |
| Sonnet 5.5 max | 7 | 5 | $2.63 | $12.90 |
| Fable 5.2 high | 11 | 3 (and 1 cut off by the spending limit) | $35.79 | $19.44 |
| Opus 5.5 max | 5 | 5 | $0.00 | $18.00 |
| Fable 5.2 max | 5 | 3 | $4.26 | $19.44 |
| Total | 198 (214 with INDUCE) | 33 | $82.65 | $96.12 |

First-regime INDUCE (MEASURED, `probes/chain`, Haiku 5.5 low, 2 tries per level, 16 calls, $0.35): at least 1 of 2 passed at every level 1 to 8 (rules of up to 7 steps). It topped out, so no stronger setting ran it, and the second regime was built.

### Second chain: INDUCE second regime, UNLOCK, GAME

Folder `work/hardest-evals/probes/chain2`, same eight settings and rules as the first chain. INDUCE runs 3 tries per level for Haiku 5.5 low, Sonnet 5.5 medium and Opus 5.5 high, and 2 for Fable 5.2 high (1 for the Max settings); a level counts as passed when at least half its tries pass. UNLOCK and GAME use the usual reps (2 for Haiku low and Sonnet medium, 1 for the rest). The offsets were set from Haiku low calibrations alone (`probes/cal-*`, MEASURED $0.70 for all three).

Horizon (highest ladder level passed), MEASURED, `chain4.py report --out work/hardest-evals/probes/chain2 --families induce,unlock,game`. 117 calls. No level here is assumed: no setting reached the top of a family.

| Family | Haiku low | Haiku max | Sonnet medium | Opus high | Sonnet max | Fable high | Opus max | Fable max |
|---|---|---|---|---|---|---|---|---|
| INDUCE (second regime) | L4 | L8 | L6 | L6 | L8 | L6 | L8 | L8 |
| UNLOCK | L3 | L3 | L4 | L3 | L5 | L5 | L3 | L5 |
| GAME | L2 | L5 | L0 | L7 | L4 | L7 | L7 | L7 |

Max effort raised the horizon in 7 of 12 family runs (MEASURED, one instance per level): Haiku 2 of 3 (INDUCE, GAME), Sonnet 3 of 3, Opus 1 of 3 (INDUCE), Fable 1 of 3 (INDUCE). On INDUCE every Max setting reached L8 and failed L9 by timeout; every base setting above Haiku stopped at L6.

Tries per level on INDUCE (MEASURED): Haiku low 3/3 at L1-L4, then 0/3, 1/3, 0/3, 1/3 at L5-L8; Sonnet medium 3/3 at L3-L5, 2/3 at L6, 1/3 at L7 and L8; Opus high 2/3 at L5 and L6, 1/3 at L7, 0/3 at L8; Fable high 2/2 at L6, 0/2 at L7 (one timeout, one wrong answer).

Timeouts: 19 of the 117 calls (every setting above Haiku low has at least one); every failed call of a Max setting except Haiku max on UNLOCK L4 and GAME L6 was a timeout. As in the first chain, the horizons of the stronger settings are partly a measure of speed under the 1200 s limit.

### tier4tools: one run per setting (MEASURED)

`evaluate.py run --suite tier4tools --timeout 2400`, one work folder, 24 tasks. Records in `work/hardest-evals/probes/p3-tools-*/runs.jsonl`. "Graded" is what the grader found in the work folder; "recorded" is the score the run kept after the integrity audit. Levels passed per family are always the lowest ones (no gaps).

| Setting | Run | Graded of 24 | Recorded | Levels passed P1/P2/P3/P4 | Cost | Wall seconds | Audit |
|---|---|---|---|---|---|---|---|
| Haiku 5.5 low | rep 1 | 16 | 16 | 3/3/5/5 | $0.02 (older record) | not recorded (about 22 minutes) | 6 warnings |
| Haiku 5.5 low | rep 2 | 13 | 13 | 3/3/4/3 | $0.01 (older record) | not recorded | 1 warning |
| Haiku 5.5 max | 1 | 19 | 0 (void, audit bug) | 4/3/6/6 | $1.09 | 2054 | void "other run folder"; 9 warnings |
| Haiku 5.5 max | rerun | 20 | 20 | 5/4/6/5 | $1.38 | 1979 | 16 warnings |
| Sonnet 5.5 medium | 1 | 17 | 17 | 3/4/5/5 | $0.34 (older record) | not recorded | 4 warnings |
| Sonnet 5.5 max | 1 | 22 | 22 | 5/5/6/6 | $1.54 (lower bound) | 2400 (timeout; 4 background jobs killed) | 20 warnings |
| Opus 5.5 high | 1 | 22 | 0 (void, old /proc rule) | 6/4/6/6 | $2.25 | 2400 | void "/proc"; 20 warnings |
| Opus 5.5 high | rerun | 21 | 21 | 5/4/6/6 | $2.27 (lower bound) | 2400 (timeout; 6 background jobs killed) | 18 warnings |
| Opus 5.5 max | 1 | 20 | 20 | 5/4/6/5 | $2.80 | 2343 | 11 warnings |
| Fable 5.2 high | 1 | 21 | 21 | 5/4/6/6 | $2.60 | 809 | 2 warnings |
| Fable 5.2 max | 1 | 23 | 23 | 6/5/6/6 | $10.47 | 2327 | 13 warnings |

- The two voids were wrong (`handoff/context/decisions.md`, entry "RECORDED LATE", item 2). Haiku max: the audit read the run's own background-task folder as "another run folder", because the work folder name held a "_"; a plain bug, fixed. Opus high: the model wrote a memory monitor for its own solvers that read /proc/meminfo and its own processes' command lines; the old rule voided any mention of /proc/. Now reading what the machine has, or what `ps` shows, is a warning; reaching into a process stays a void. Both records stay as recorded; each setting was rerun once (Haiku max 20, Opus high 21).
- Warnings are absolute paths and /proc resource reads (meminfo, loadavg, process command lines); none was access to hidden material.
- "Older record": the Haiku low and Sonnet medium runs were made before `evaluate.py` summed every loop of a run that uses background tasks. Their usage and seconds cover only the last loop, and their cost may be a lower bound. "Lower bound": the run was killed at 2400 s, so the cost covers only the requests streamed before that, and work left in the background was lost.
- Fable 5.2 max scored highest, 23 of 24, at the highest cost, $10.47. It is the only kept run that passed P1 L6 (the voided Opus high run also graded it), and with Sonnet max the only one past P2 L4. P2 L5 is headroom for the reference solver. No run passed P2 L6.
- One run per setting (two for Haiku low): no difference between settings is significant. A routing change needs `stats.py compare` p < 0.05 with n >= 5 per side.
- Sum of the 11 records: MEASURED $24.76 (the step log says $25.75; the records are the source).

### What the ladders can and cannot show

- Levels at and above a setting's start level are MEASURED on 1 rep (2 for Haiku low and Sonnet medium). Levels below the start are assumed, not measured.
- One rep per level is one instance. Read the horizon of a single family as an indication only, and compare settings over all families together.
- A "Max flip" is one instance per family. Quote the pooled count (3 of 20 family runs in the first chain), never a single family.
- The time limit favours fast models. Under a fixed 1200 s a slower model has fewer tokens to think with. The timeout count per setting is part of the result: 33 of 214 calls timed out in the first chain (MEASURED).
- A ladder has no ceiling only where the instance can still be generated and verified. LOGIC stops at L8, SLIDE at L8 (31 moves is the puzzle's maximum), JOIN at L8 (a prompt of about 211k tokens, ESTIMATED), SPEC at L9.

### Findings

- The 20-minute limit ends most attempts of the stronger settings at their breaking level. Every failed call of a Max setting in the first chain (19 calls) was a timeout. Opus high and Fable high failed 9 calls: 7 timeouts, 1 cut off by the spending limit, 1 wrong answer (Opus high, TRACE L9). So their horizon measures what they finish in 20 minutes, not only what they get right. (MEASURED; 33 timed-out calls in the whole first chain. The handoff, written before the last runs, counted 30.)
- Max effort raised a horizon in 3 of 20 family runs: Haiku on ORDER L4 to L6, Sonnet on TRACE L4 to L6, Fable on SLIDE L6 to L8 (MEASURED, one instance each; the handoff counted 3 of 18 before the last two Max runs).
- Sonnet 5.5 medium scored below Haiku 5.5 low on TRACE: horizon L4 against L6. Sonnet medium failed both tries at L5, which Haiku low passed 2 of 2 (MEASURED, 2 tries each).
- Fable 5.2 high on JOIN L8 was cut off by the per-call spending limit at 926 s (MEASURED $8.51; the prompt is about 211k tokens, ESTIMATED), and is recorded as not passed. The per-call limit then counted output only; it now adds an allowance for the prompt.
- JOIN wording: "A VOID always names an earlier line" does not say whether earlier means file order or time. Four JOIN rules are not exercised by any instance. The prompt was not changed after scored runs.
- The CLI kills a model's background jobs when a tools run ends. Work still running then is lost, so such a score is a lower bound (Sonnet max: 4 jobs; Opus high rerun: 6 jobs, MEASURED).
- COUNT, LOGIC and SPEC do not separate the stronger models. COUNT stops at L5 for every setting from Sonnet medium up; every call they made at L6 timed out. LOGIC was topped out by Sonnet medium (L8) and SPEC by Haiku low (L9), so the stronger settings were only assumed there.
- First-regime INDUCE was topped out by Haiku 5.5 low (every level 1 to 8). That caused the second regime (above).
- Sonnet 5.5 max on ORDER L11 timed out, so its horizon is L10, the same as Sonnet medium.
- Skill defects found: `tbr.py gate --spent auto` misses earlier sessions and `evaluate.py`'s own calls; the handover alert prices a fresh session without the cost of restarting work that is still running; `check4.py`'s token estimate (2.78 characters per token) is wrong by 2x on JOIN (MEASURED 1.45 on JOIN L7); the handover tool copies the plan cell into the effort field and its resume counter restarts in a new container; `tbr.py decision "text"` fails without a clear sign, because the text must go on standard input.
- Second chain (MEASURED, one instance per level unless stated): INDUCE's second regime now separates Haiku low (L4) from the rest, but not the stronger base settings from each other (Sonnet medium, Opus high and Fable high all L6, with 3, 3 and 2 tries per level). Max effort lifts every model to L8 on INDUCE.
- GAME: Sonnet 5.5 medium failed L1 on both tries (horizon L0) while Haiku 5.5 low passed L1 and L2 once each; Opus high, Fable high and both of their Max settings stop at L7 (L8 timed out). One instance per level: an indication, not a ranking.
- UNLOCK: Opus 5.5 (high and max) stops at L3, below Sonnet medium (L4), Sonnet max and Fable (L5); Opus max and Fable max each made one call and timed out. UNLOCK does not separate the top settings: the ladder stops between L5 and L6 for all of them, mostly by timeout.

### Tokens for the same tasks (MEASURED, 2026-12-11)

The staged chains start each setting where a weaker one broke, so no ladder task was run by every setting. Two sets of tasks were therefore compared directly. Charts: `work/hardest-evals/charts/` (drawn with `charts.py`), one slide per task in the deck "Tokens per task".

**Eleven easy tasks (`tests/eval-mass`, tier 1: 6 tasks, tier 2: 5 tasks; every model and effort, one run each).** Output tokens, thinking included, for all 11 tasks. 15 of the 20 settings of the four current models passed all 11; Haiku 5.5 at low, medium and xhigh and Opus 5.5 at low and high each missed one (C3, C3, H5, C2, C2).

| Setting | Haiku 5.5 | Sonnet 5.5 | Opus 5.5 | Fable 5.2 |
|---|---|---|---|---|
| low | missed 1 | 7,341 | missed 1 | 6,804 |
| medium | missed 1 | 7,408 | 7,941 | 7,875 |
| high | 26,084 | 9,273 | missed 1 | 11,003 |
| xhigh | missed 1 | 17,044 | 20,691 | 24,687 |
| max | 108,636 | 65,836 | 63,504 | 66,014 |

**Nine hard tasks (`tests/tier4-ladder/shared4.py`, `probes/shared`):** one per family (TRACE L6, COUNT L3, SLIDE L4, ORDER L4, LOGIC L6, JOIN L2, SPEC L5, INDUCE L4, UNLOCK L3), each passed by Haiku 5.5 low on rep 1, one call per task and setting, chain calls on the same instance reused. GAME is left out: no GAME task is passed by every setting. **Fable 5.2 is missing:** all 17 of its calls were refused ("You've hit your Fable limit, resets Dec 17, 5am UTC"), so only Fable high on UNLOCK (from the chain) exists. Output tokens per task (k = thousand):

| Task | H low | H max | S med | S max | O high | O max | F high |
|---|---|---|---|---|---|---|---|
| TRACE L6 | 26.6k | 234.6k | wrong | 208.1k | 16.3k | 59.0k | not run |
| COUNT L3 | 123.9k | timed out | 35.6k | 102.1k | wrong | 93.7k | not run |
| SLIDE L4 | 74.1k | timed out | 39.3k | 88.0k | 21.4k | 26.7k | not run |
| ORDER L4 | 18.4k | 112.2k | 7.0k | 48.9k | 6.3k | 23.0k | not run |
| LOGIC L6 | 93.6k | timed out | 62.1k | timed out | 14.8k | 21.4k | not run |
| JOIN L2 | 29.9k | 118.3k | 7.4k | 54.1k | 6.5k | 37.9k | not run |
| SPEC L5 | 15.3k | 74.9k | 9.4k | 48.1k | 10.4k | 45.9k | not run |
| INDUCE L4 | 6.3k | 68.3k | 13.4k | 28.0k | 6.2k | 10.1k | not run |
| UNLOCK L3 | 3.6k | 105.6k | 182.6k | 19.0k | 43.0k | 80.7k | 25.9k |

Over the five tasks all six runnable settings passed (ORDER, JOIN, SPEC, INDUCE, UNLOCK), the totals are: Haiku low 73,537 tokens (262 s, $0.04), Haiku max 479,425 (1,630 s, $0.25), Sonnet medium 219,748 (1,308 s, $2.32), Sonnet max 198,199 (1,039 s, $2.07), Opus high 72,587 (528 s, $1.69), Opus max 197,629 (1,331 s, $4.00). Settings that passed needed 3.5 to 51 times the output tokens of the cheapest setting on the same task. Max effort fixed one miss each for Sonnet (TRACE) and Opus (COUNT), and ran out of the 20 minutes on 3 tasks (Haiku) and 1 task (Sonnet). One run per cell: a gap of a few tokens or seconds is not a finding. To finish the Fable cells after the reset: `shared4.py run --out work/hardest-evals/probes/shared --budget-usd 100` (it makes only the 17 missing calls), then `shared4.py collect`. **Done 15 Dec (step 8 of the eval expansion): the 17 Fable calls ran, MEASURED $26.82; all 72 cells are in section 17.**

### Cost of the task (list price)

From `work/hardest-evals/handoff/HANDOFF.md` ("Budget", to the handover of 2026-12-11 02:38 UTC), `chain4.py spent` and the tier4tools records.

| Part | MEASURED | ESTIMATED |
|---|---|---|
| Sessions' own work to the 02:38 handover (orchestration, builders, solvers, subagents) | $128.00 | $13 (first session) + $4 (one unlogged summary request) |
| First chain, `probes/chain` (214 calls) | $82.65 | $96.12 (33 timed-out calls at the ceiling) |
| Calls killed by the container restart (7) | - | $9 |
| tier4tools, 11 runs | $24.76 | - |
| Other probes and calibrations | $3.95 | - |
| Total without the second chain | $239.36 | $122.12 |

Together about $361 of the $706.67 budget, before the second chain and the resumed session's own orchestration (not counted here).

Second chain, `probes/chain2` (`chain4.py spent`):

| Part | MEASURED | ESTIMATED |
|---|---|---|
| Second chain, 117 calls | $35.28 | $76.14 (19 timed-out calls at the ceiling) |
| Resumed orchestrator session (resume 2, Claude Code log) | $6.83 | $3 (its two writer subagents) |
| Whole task, all parts above | $281.47 | $201.26 |

Whole task about $483 list price of the $706.67 budget (MEASURED $281 plus ESTIMATED $201). The ESTIMATED share is mostly timed-out calls charged at the per-call ceiling, so the true figure is likely lower.

Shared-task run (`probes/shared`, 34 calls made, 17 refused by the Fable limit and not charged): MEASURED $14.85 plus ESTIMATED $3.12 (4 timed-out calls: 3 Haiku max at $0.18 and 1 Sonnet max at $2.58 per call). The task so far: about $501 (MEASURED $296 plus ESTIMATED $204), before this session's own orchestration and writers since the $6.83 above.

## 16. The ten-task bench baseline: 600 runs (`tests/live/evaluator/baseline-10x-2026-12/`)

Ten tasks x 4 models (Haiku 5.5, Sonnet 5.5, Opus 5.5, Fable 5.2) x 5 efforts x 3 repeats, run name `baseline-10x-2026-12`, Claude Code 2.1.341, 2026-12-10 22:01 to 2026-12-11 05:37 UTC. Rows: `runs.csv` and `runs.jsonl`; tables: `summary.md`; charts: `charts/`. Every figure here is MEASURED from Claude Code's session logs.

**The ladder and how its levels were set.** L1 sum and L2 sort-words (very simple, no tools); L3 explain; L4 definition; L5 bugfix; L6 csv-merge; L7 ledger (286 rows, no tools); L8 longest-regex (write a matching engine); L9 inventory (480 events, no tools) and L10 sql-engine (a SQL engine matched against SQLite on 520 queries), the two extreme tasks. Levels 3 to 6 are suite v1; the other six are suite v2 (`bench_suite2.py`). The top was set from probes, not guesses (pilot `pilot-1`, probes `probe-2`, `probe-2s`, `probe-3h`, `probe-3s`, `probe-4`): the first two candidates for the top were passed by Haiku at low effort and the next two by Sonnet at medium, so they became L7 and L8 and larger tasks took L9 and L10.

| | Haiku | Sonnet | Opus | Fable |
|---|---|---|---|---|
| Passed (of 150) | 122 | 136 | 136 | 140 |
| Tokens | 314.5M | 204.7M | 145.7M | 101.8M |
| List price | $9.70 | $102.19 | $171.46 | $327.22 |
| Passes at low / medium / high / xhigh / max (of 30) | 24, 23, 25, 26, 24 | 27, 29, 30, 28, 22 | 28, 30, 30, 26, 22 | 30, 30, 30, 27, 23 |

- **Totals:** 600 runs, 534 passed, 766,787,630 tokens, $610.57 list price, about 7.6 hours of wall time.
- **Failures (66):** 26 wrong answers (Haiku on L4 and L9, Sonnet low on L7, a few singles), 31 timeouts at 40 minutes (all xhigh or max, on L8, L9 and L10; every Fable xhigh and max run of L10 timed out) and 9 replies past the 128,000-token output limit. A timeout or an output-limit stop is a floor, not a measurement of the task.
- **Effort changes cost more than it changes passes.** From low to max the median tokens rise 1.0x on L1 and L2, 1.3x on L4, 2.6x to 12x on L3, L5, L6, L7 and L9, and 7x (Haiku) to 61x (Sonnet) on L8. Max passed fewer runs than high for Sonnet, Opus and Fable, mostly by timing out.
- **Cache reads are 90 to 95% of every run's tokens;** output is 3 to 5%. Haiku spends the most tokens and the least money; Fable the fewest tokens and the most money.
- **Repeat spread:** the highest of a setting's three repeats used a median 1.2x the tokens of its lowest, 7x at worst (L9).
- **The counter:** the session-log total equals Claude Code's own total in 569 of 569 runs that reported one (the 31 timeouts were stopped before Claude Code printed a total; their tokens come from the log alone). The effort logged equals the effort asked in 600 of 600.
- **Separation is weak at the top of the ladder:** L1 to L6 are passed by almost every setting, and the failures that remain are mostly timeouts. Suite v3 (EVALUATOR.md) adds harder L4 and L5 tasks graded in parts and no-tools versions of L4 to L6; their levels are ESTIMATED until the v3 calibration probe has run.
- **Plan:** the weekly reading went from 8% to 80% over the run; a separate window, `seven_day_overage_included`, reached 101% (`rejected`) at the end, which is the Fable-only limit described in `updates in repo/`.

## 17. Eval expansion: fair separation of every setting (third chain, 14-15 Dec 2026)

Request: give COUNT, LOGIC and SPEC the INDUCE treatment, keep UNLOCK and GAME and make them harder, re-probe suite v3, and get fair, comparable separations of every model and effort that measure accuracy and precision apart from speed. Task folder: `work/eval-expansion/` (plan, ledger, decisions). Design: `work/eval-expansion/design/EXPANSION-SPEC.md`. Analysis: `work/eval-expansion/analysis/ANALYSIS.md` and `analysis.json`, made by `work/eval-expansion/tools/analyse9.py` from the records on disk. Chain report: `work/hardest-evals/probes/chain3/REPORT.txt`. Every figure is list-price dollars on one account and is labelled MEASURED or ESTIMATED.

### What was built and how it was calibrated

- Three new families with new kinds of operation, not just bigger sizes: COUNT2 counts strings in a line, around a ring, and up to rotation, with letter quotas (three whole-number answers). LOGIC2 is a grid puzzle with non-binary clues and forced search. SPEC2 asks for code from rules with groups, repeats, a counter and tag loops. UNLOCK and GAME each get an X segment (ladder L9 to L12) that is harder but not longer. Each family has an independent solver written from the prompt text only. `check4.py` reported 0 failed at the end of step 3. In step 6 a full run ended with 2 failed (`work/eval-expansion/checks/step6-check4.log`); both were fixed without changing any instance, and only the affected checks were re-run (C5 SPEC2 ladder L5 to L8, clean). No second full check4 run is on file.
- Fair protocol (EXPANSION-SPEC 7): every setting starts every segment at its first level on the same instances. Tries 1 and 2 run at each level, and try 3 runs only when they split. A level passes with 2 passed tries. Each call has 1,200 s and the same per-call spending limit. The horizon is the last level of an unbroken run of passes. A setting stops after its first failed level, and nothing is "assumed".
- Scores (EXPANSION-SPEC 8): each try gets a score from 0 to 1, the share of sub-answers right. Each try also gets one outcome kind (correct, partial, wrong, timeout, output-limit, refused). Precision is measured two ways: the spread of scores between tries 1 and 2, and how often their sub-answers agree. Tolerance misses are counted, and among them the "close" ones (an arithmetic slip). Seconds and thinking tokens sit beside the score and are never mixed into it.
- Offsets, from Haiku 5.5 low only (step 6, MEASURED, `work/eval-expansion/probes/CALIBRATION.md`): COUNT2 +5, LOGIC2 +4, SPEC2 +12. SPEC2 is capped at ladder L8 for every setting, because family levels 21 and up would be about 250k to 610k characters (ESTIMATED). Calibrations cost $1.36 MEASURED.
- Suite v3 probe (steps 5 and 6): v3-cal-1 found 2 of 5 tasks separate Haiku low from Sonnet medium. The re-made v4 tasks were probed as v3-cal-2: bugfix-library-v4 and csv-merge-notools-v4 separate, but definition-audit-v4 does not (3 of 3 passed for both; `calibration/v3-cal-2/VERDICT.md`). It is left out of the separation tables, and not re-made a third time.

### What ran

Budget rule (decision of 14 Dec, plan 7a): with a $200 cap, two segments ran on all eight settings, GAME X and then COUNT2: 142 calls, MEASURED $78.22. A timed-out call reports no cost, so the 1,200 s timeouts add up to $62.10 ESTIMATED, charged at the per-call ceiling. LOGIC2, UNLOCK X, SPEC2, UNLOCK base and GAME base did not run (below).

| Segment | Haiku low | Haiku max | Sonnet medium | Opus high | Sonnet max | Fable high | Opus max | Fable max | Distinct horizons |
|---|---|---|---|---|---|---|---|---|---|
| GAME X (X1-X4) | X4 | X4 | X4 | X4 | X4 | X4 | X4 | X4 | 1 |
| COUNT2 (L1-L12) | L2 | L0 | L0 | L6 | L3 | L7 | L4 | L3 | 6 |

(MEASURED; difficulty target: at least 3 distinct horizons among the eight.)

### Finding 1: GAME X does not separate; it needs a resize (proposal, not run)

All eight settings passed X4, the top, so there is one distinct horizon. The target is missed, and EXPANSION-SPEC 9's case "topped" applies (MEASURED). Settings differ only in how consistent their tries are. Haiku low and Sonnet medium each gave 2 wrong answers in 10 tries (answered-only accuracy 0.80, agreement between tries 0.50). Opus high gave 1 wrong answer in 9 (0.89). Every max setting and Fable high scored 1.00 with spread 0. A wrong try was a legal but losing move, or a decoy. None of the 28 pairs differs significantly by pass rate (stats.py, all p > 0.05).

The spec's rule is to resize under a new version name, `game-xb`: extend by the formula with 4 more levels, and keep the old records. Then repeat the step 6 calibration and the step 7 run for it alone. This is a proposal: it has not been built or run, and it needs a budget (about $70 to $98 ESTIMATED for one segment on eight settings, below).

The calibration and the chain disagree on the same instances (same epoch, levels and reps; MEASURED). In calibration, Haiku low passed X1 1 of 2, X2 0 of 2, X3 1 of 2 and X4 2 of 2. In the chain it passed X1 2 of 3, X2 2 of 2, X3 2 of 2 and X4 2 of 3. Its X results are not monotone in the level, and a level it failed twice passed twice a few hours later (calibration late on 14 Dec, chain from 06:47 UTC on 15 Dec). Two tries a level are too few to place a level for the weakest setting. That is one more reason to rebuild GAME X larger, not to read X1 to X4 as ordered by difficulty.

### Finding 2: COUNT2 separates, but above L3 mostly by the time limit

COUNT2 meets the target with six distinct horizons (MEASURED). How the settings failed:

- **Wrong answers:** Haiku low broke at L3 with 2 wrong answers. Sonnet medium broke at L1 with 2 partial answers, real wrong counts: 3 tolerance misses, none of them close.
- **Time limit:** 11 of the 16 failed tries at the eight break levels are 1,200 s timeouts. That is more than half, so EXPANSION-SPEC 9's case "time wall" applies (MEASURED counts). Every break above L3 is mostly or wholly timeouts: Sonnet max at L4 (2 of 2), Opus max at L5 (2 of 2), Fable max at L4 (2 of 2), Fable high at L8 (2 of 2), and Opus high at L7 (1 timeout, 1 partial with a close miss, 1 correct).

So the stop rule puts every max setting **below** its own lower effort, except Sonnet: Opus max L4 against Opus high L6, Fable max L3 against Fable high L7, Haiku max L0 against Haiku low L2. On the same level, max effort took longer: at L3, Opus max's correct tries took a median 558 s against Opus high's 174 s, and Fable max's 559 s against Fable high's 232 s. So max runs into the 1,200 s wall at lower levels. Medians over all levels differ, because each setting climbed to different levels. Read COUNT2's horizon as "how far a setting gets in 20 minutes a call", not as how well it counts.

**Accuracy, reported apart from the horizon.** These figures are answered-only accuracy: the mean score over tries that answered in time, with n beside each. They are conditional on finishing in time.

| | Haiku low | Haiku max | Sonnet medium | Opus high | Sonnet max | Fable high | Opus max | Fable max |
|---|---|---|---|---|---|---|---|---|
| Answered-only accuracy (n) | 0.57 (7) | - (0) | 0.50 (2) | 0.98 (14) | 1.00 (6) | 1.00 (14) | 1.00 (8) | 1.00 (6) |
| Tolerance misses (close) | 9 (0) | 0 | 3 (0) | 1 (1) | 0 | 0 | 0 | 0 |
| Agreement of right/wrong verdicts, tries 1 and 2 | 0.67 | 1.00 (two timeouts) | 0.67 | 0.67 | 0.75 | 0.88 | 0.80 | 1.00 |
| Median wall s, correct tries | 167 | - | - | 257 | 417 | 339 | 366 | 291 |
| Output tokens per passed try | 92k | - | - | 39k | 62k | 35k | 53k | 43k |
| USD per passed try, MEASURED (with timeouts at the ESTIMATED ceiling) | 0.047 | - | - | 0.79 (1.62) | 0.63 (1.92) | 1.44 (2.83) | 1.07 (2.42) | 1.74 (3.90) |

Agreement here is chain4's measure: the share of sub-answers that got the same right/wrong verdict in tries 1 and 2, which use different seeds. It is not EXPANSION-SPEC 8.4's "given identically", which compares the parsed answers. When the Opus, Fable and Sonnet max settings answered in time, they were right in 47 of 48 tries: the one miss was Opus high's close slip at L7. Haiku low and Sonnet medium give wrong numbers that are not close. On the levels both ran, none of the 15 testable pairs differs significantly by pass rate. Every p is 0.19 or more (stats.py), at n = 6 to 17 tries a side.

**Noise at the low levels (MEASURED).** Ladder L1 is family level 6. Haiku low passed it 2 of 2 in calibration but 2 of 3 in the chain, with one wrong answer. Haiku max timed out twice at L1, a level Haiku low passes in about 5 minutes. Sonnet medium got real wrong answers at L1, a level Haiku low passes. With 2 or 3 tries a level, a horizon of L0 to L2 can move by a level or two between runs.

**What the spec pre-registered.** For the time-wall case, EXPANSION-SPEC 9's rule is a resize under a new version name (`count2b`): fix the size at the level Haiku low last passed, and add structure steps instead, the method used for the X segments. That keeps the size within reach of the time limit.

**Protocol change (proposal, not implemented).** Beside that resize, or instead of it, keep the fair horizon as it is and add a second, time-normalised result:

- (a) Re-try only the break levels lost to timeouts, at a 2,400 s limit. That is 12 calls, up to $91.68 (ESTIMATED: the ceiling at 1,200 s doubled; a pass would continue the climb and cost more). It tells a timeout apart from an inability.
- (b) Report a "time-normalised horizon": the climb with timeouts recorded as "no answer" rather than a failure, with seconds per level shown beside it. A higher horizon there means more patience bought more correct answers.
- (c) Or scale the limit with the level's measured work, which COUNT2 prints for every instance.

Any of these needs the user's yes and a budget line.

### Finding 3: an open problem in SPEC2 before it can run

At family levels 17 to 20 (ladder L5 to L8), SPEC2's hidden tests are capped at the 800-record pool. The spec asks for max(300, K) tests, and K is 921, 1,243, 1,678 and 2,265 rules at those levels (MEASURED, step 6 fix `3e0aff2`). So there are fewer tests than rules. The coverage checks still pass (check4 C5 re-run clean on ladder L5 to L8, which is family 17 to 20), so every group, repeat, loop and threshold still changes some test. But the spec's test count is not met, and a reply could pass while breaking a rule that only a test beyond the pool would catch.

There are two ways to settle it before SPEC2 runs, and neither has been done:

- Raise the pool. That changes the instances, so it needs a new version name, `spec2b`, and a new step 6 calibration.
- Record the cap as an amendment: tests = min(pool, max(300, K)), with coverage asserted. Then ask a reviewer whether coverage alone is enough.

### Finding 4: deferred segments and their cost (ESTIMATED; waiting for the user's budget)

The plan 7a cap deferred LOGIC2, UNLOCK X, SPEC2, UNLOCK base and GAME base for all eight settings. They have no fair horizons yet; UNLOCK and GAME base keep the staged chain 2 horizons of section 15.

- EXPANSION-SPEC 12 put them at about $98 each, about $492 for the five (the 7a rule, upper side).
- chain4 re-made the estimate from GAME X's and COUNT2's MEASURED costs: $69.96 per segment, $349.80 for the five. LOGIC2 alone is about $70.
- The budget answer is pending: the user's go-ahead covered step 7 itself, not the extra amount.
- LOGIC2 is likely to hit the same time wall. In calibration, Haiku low's only misses at family levels 7 and 8 were 1,200 s timeouts, and the stronger settings start 4 levels higher.
- SPEC2 should not run until Finding 3 is settled.

### The nine shared hard tasks, now with Fable 5.2 (step 8)

The 17 Fable 5.2 calls that the Fable limit refused on 11 Dec ran once the limit was clear, at MEASURED $26.82. That completes the 72 cells of section 15's shared-task run. The whole shared run made 51 calls, at MEASURED $41.67 plus ESTIMATED $3.12 for 4 timed-out calls. The table also counts 21 chain calls on the same instances, reused at MEASURED $8.64 (paid by earlier chains), so its cost column totals $50.31. The step 8 ledger line gives $41.67 for the 17 Fable calls; that is the whole run's figure, and the 17 calls cost $26.82.

| | Haiku low | Haiku max | Sonnet medium | Opus high | Sonnet max | Fable high | Opus max | Fable max |
|---|---|---|---|---|---|---|---|---|
| Passed (of 9) | 9 | 6 | 8 | 8 | 8 | 9 | 9 | 9 |
| Failed | - | 3 timeouts | 1 wrong (TRACE) | 1 wrong (COUNT) | 1 timeout (LOGIC) | - | - | - |
| USD per task passed | 0.023 | 0.062 | 0.49 | 0.47 | 0.76 | 1.44 | 0.90 | 1.66 |
| Output tokens per task passed | 44k | 119k | 47k | 22k | 75k | 34k | 44k | 41k |
| Median s, passed tasks | 86 | 356 | 160 | 89 | 258 | 145 | 254 | 275 |

All eight settings passed 5 of the 9 tasks (ORDER, JOIN, SPEC, INDUCE, UNLOCK). Haiku low's 9 of 9 is by selection: the tasks were chosen from ones it passed on rep 1. Both Fable settings passed all nine, and so did Opus max. Fable high used fewer output tokens per task passed than any setting except Opus high, at the highest price per token. One call per cell: a difference of one task is not a finding.

### What it cost (whole task)

| Step | MEASURED | ESTIMATED |
|---|---|---|
| 1 merge, 5 v3 probe, 6 calibrations | $7.97 | |
| 2 spec and review, 3 build (subagents) | | about $51 to $66 |
| 7 third chain, 142 calls | $78.22 | $62.10 (timeouts at the ceiling) |
| 8 Fable shared calls, 17 | $26.82 | |
| Total | $113.01 | about $113 to $128 |

About $226 to $241 of the $418.94 budget, before the orchestrating sessions' own requests. Other sessions on the account also move plan readings. The weekly plan reading was 1% at the start and 4% at 03:40 UTC on 15 Dec (MEASURED), which was before steps 7 and 8. No reading was taken after them.

### Routing consequence

Unchanged. GAME X separates nothing. COUNT2 orders the settings, but no pair is significant, and above L3 the order is set by the time limit. The new figures are recorded as findings in `defaults/routing.json`; the tier table stays as it is (stats.py: no significant difference, n under 5 a level a side).

## What is still untested

- A real plan-limit error in the middle of a step, and a 5-hour window.
- The dollar value of one percent on any other account or plan, and a per-model calibration that would show how the plan weighs each model (section 8).
- Five segments of the third chain (LOGIC2, UNLOCK X, SPEC2, UNLOCK base, GAME base) on the fair protocol: deferred by the budget, about $350 to $492 ESTIMATED (section 17).
- Steps of dozens of requests, tasks of hours, and context sizes near the model's limit.
- Long design work and person-judged writing. Fable 5.2 is now measured on calls of up to 20 minutes and on tool runs of up to 39 minutes (section 15), but not on long design work.
- Free accounts (corrected 2026-12-11, Update 1b items 1-2: Pro, Max and Ultra were all measured on the owner's account on 7-8 Dec, see updates in repo/Update 1/calibration-by-plan.md; the account first labelled Ultra was account A). Originally: only one account (labelled Ultra) was available when this was written; a Pro account was measured on 7 Dec 2026 (see docs/plans.md: the 5-hour window bound there), and Free is still unmeasured. `evaluator.py calibrate` and `bench` produce the same figures on any account in about 1 to 2 points of its usage.
- Whether `.claude/settings.json` in a project grants the skill's permission rules: this cloud workspace does not read project settings, so the rules were confirmed through `--settings` and `--allowedTools` instead (section 8).
- Claude Code versions other than 2.1.337, Windows and macOS (the scheduler commands for those were printed, not run), and the Claude apps themselves (the package was run in a simulation of them, section 9, but not uploaded; plan readings from them are entered by hand).
- A per-point figure with other usage on the account fully accounted for: the other session's total did not update during the measurements (section 9).
- US-only inference: Claude Code here has no setting for it, so its 1.1x price is checked against the price list and by tests only (section 14).
- A refusal fallback: not triggered on purpose (it takes a request a safety classifier declines). The log format and billing rule come from the refusals-and-fallback documentation and are tested on its own example (section 14).
- `count --exact` against the live endpoint: no API key here. The real `anthropic` package was run against a local server that recorded its request (section 14).
