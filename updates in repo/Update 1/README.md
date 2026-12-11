# Update 1

Compiled 2026-12-11 (UTC), on top of the base folder [`../`](../README.md) (written 2026-12-11 20:22 UTC on branch `ccr-67329ae2-cwx5pb`, commit `4d63ae5`, copied here unchanged). Like the base folder, it holds only what is not already written down in this repository's `main`, and points at the rest. **Every figure carries the date and UTC time of the readings or runs it rests on.**

## New here

| File | What it adds |
|---|---|
| [calibration-by-plan.md](calibration-by-plan.md) | **Pro, Max and Ultra measured on one account** (2026-12-07 and 08, from the Compiler project's sessions), the plan timeline with every change and reset, Ultra re-measured over 600 readings (2026-12-10 22:01 to 2026-12-11 05:36 UTC), and **Ultra's weekly Fable limit** identified and sized. |
| [plans.json](plans.json) | The same, machine-readable, each figure with its UTC span and kind. |
| [measurements-since-base.md](measurements-since-base.md) | Headlines and locations of five branches' measurements made after `main` (2026-12-09 to 2026-12-11), plus what the Compiler sessions learned about measuring. |
| [open-items.md](open-items.md) | Corrections to the base folder, conflicts between sources, and what is still unmeasured. |

## Retrieval log: when each piece of data was taken, recorded and retrieved

Three times for each source, all UTC: **collected** (when the plan was read or the runs ran), **recorded** (the commit that put it in git) and **retrieved here** (when this compilation fetched it: Token-Evaluator- branches 2026-12-11 20:32:01, Compiler branches 20:32:15; files read 20:32 to 20:35; folder first pushed 20:38, this log added 20:40). "How read" says how the original session got the plan figure: **probe** = `token_counter.py limits --probe` or the bench's own reading (MEASURED by script), **owner** = a figure the owner read in Settings > Usage and typed (MEASURED by a person), **log** = Claude Code's session logs.

| Data | Collected (UTC) | How read | Recorded: repository, branch, commit (UTC) | Retrieved here (UTC) |
|---|---|---|---|---|
| Ultra-labelled readings, 1,009 (base folder) | 2026-12-06 16:38 to 18:52 | probe | Token-Evaluator-, `main` `97e29ec` (2026-12-07 21:10), `tests/live/evaluator/ultra-cloud-2026-12/` | 2026-12-11 20:31:41 |
| Base folder `updates in repo` | compiled 2026-12-11 | - | Token-Evaluator-, `ccr-67329ae2-cwx5pb` `4d63ae5` (2026-12-11 20:22:03) | 2026-12-11 20:32:01 |
| Same base copied by another session | - | - | Token-Evaluator-, `claude/eager-brahmagupta-eafxl0` `5d6361d` (2026-12-11 20:25:11) | 2026-12-11 20:32:01 |
| "Plan before Pro" weekly 25 % | 2026-12-06 21:10:51 | probe (`init`) | Compiler, `ccr-5de7fa6e-ud0c6z`, `handoff/2026-12-06-merge/tbr-step5/handoff/metrics.jsonl` | 2026-12-11 20:32:15 |
| "Plan before Pro" weekly 68 % | 2026-12-07 14:45 | probe | same branch, `tbr-step6/handoff/REPORT.md` (written 2026-12-08 01:28:53) | 2026-12-11 20:32:15 |
| Pro readings (5-hour 30 % to 97 %, weekly 5 % to 16 %) | 2026-12-07 about 20:30 to 21:15 | owner (the probe returned no limits there) | Token-Evaluator-, `main` `97e29ec`, `docs/plans.md` (2026-12-07 21:10) | 2026-12-11 20:31:41 |
| Pro dollars a point (at least $0.244 and $1.48) | derived 2026-12-11 from the readings above and a subagent run of that day | - | Token-Evaluator-, `claude/tender-brahmagupta-vrjbk7` `33eeea7` (2026-12-11 20:21:38), `work/hardest-evals/charts/make_plan_data.py` | 2026-12-11 20:32:01 |
| Max row 1 | 2026-12-07 21:15 to 21:55 | owner | Compiler, `ccr-5de7fa6e-ud0c6z`, `handoff/2026-12-06-merge/tbr-step6/TOKEN-ALLOCATION.md` (file last changed `bf89c0b`, 2026-12-08 04:08:25; branch head `40ab352`, 2026-12-08 13:19:08) | 2026-12-11 20:32:15; file read 20:34:09 |
| Max rows 2 to 8 | 2026-12-07 22:01 to 23:07 (each row's times in the file) | probe, with owner checks at 22:10 and 22:21 | same file | same |
| Ultra rows 9 to 22, 5-hour reset | 2026-12-07 23:08 to 2026-12-08 04:10; reset 04:00 | probe | same file | same |
| Fold run reading (5-hour 77 %, weekly 20 %) | 2026-12-08 01:26:31 | probe (`init`) | Compiler, same branch, `handoff/2026-12-08-fold/tbr/handoff/metrics.jsonl` | 2026-12-11 20:32:15 |
| 600-run baseline, 600 plan readings, Fable-limit sub-window | 2026-12-10 22:01:28 to 2026-12-11 05:36:31 (one reading per run, each with its own time) | probe (the bench reads the plan after every run) and log | Token-Evaluator-, `claude/eager-galileo-9g5zpo` `b8fc529` (2026-12-11 19:59:26), `tests/live/evaluator/baseline-10x-2026-12/runs.jsonl` | 2026-12-11 20:32:01; file read 20:33:18 |
| Fable refusal "resets Dec 17, 5am UTC" | 2026-12-11, time not logged (before the 19:13:35 commit) | the model call's error message | Token-Evaluator-, `claude/tender-brahmagupta-vrjbk7` `1559ff2` (2026-12-11 19:13:35), `RESULTS.md` section 14 | 2026-12-11 20:32:01 |
| Hardest suites, cost per task, plan-usage charts | 2026-12-10 to 2026-12-11 20:21 | log | Token-Evaluator-, `claude/tender-brahmagupta-vrjbk7` `33eeea7` (2026-12-11 20:21:38) | 2026-12-11 20:32:01 |
| Pricing and token counts against real sessions | 2026-12-10 | log | Token-Evaluator-, `claude/magical-ritchie-mm5f44` `5aa09ff` (2026-12-10 23:51:40) | 2026-12-11 20:32:01 |
| Harder-suite verification | 2026-12-10 | log | Token-Evaluator-, `claude/charming-galileo-bpej0j` `fff5163` (2026-12-10 21:51:47) | 2026-12-11 20:32:01 |
| Orchestrator default opus/high | decided 2026-12-09 | - | Token-Evaluator-, `ccr-7b0f6c83-f8vwt5` `cba5352` (2026-12-09 19:13:49) | 2026-12-11 20:32:01 |
| Older branches, nothing new | - | - | Token-Evaluator-, `ccr-77afe032-o2v32z` and `ccr-f5a1360b-tgzqci` `e4156b0` (2026-12-06 22:10:42) | 2026-12-11 20:32:01 |

The same Compiler files are also on `ccr-5756739d-dxf694`, `ccr-c51c927a-rdkhdg-merge` and `ccr-f177fc09-nrpnrs`. Anything retrieved after 20:32 UTC on 2026-12-11 (for example a commit pushed later by a session still running) is not in this update.

None of these branches is merged into `main` yet. Once they are, these pages should point at the merged records instead of summarising them.
