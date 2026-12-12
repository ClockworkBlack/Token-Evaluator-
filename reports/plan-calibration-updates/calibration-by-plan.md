# Calibration by account type

**Only one account has been measured: one labelled Ultra** (cloud workspace, Claude Code 2.1.337, 2026-12-06 and 07). No Free, Pro, Max 5x, Max 20x or Team account was available, so for those this page gives the procedure and what to expect from the tools, **not numbers**. No plan's figure is scaled from another's here: the ratio between plans has not been measured by this project, and a published multiple is a statement about limits, not about what a point is worth in list-price dollars. Labels: MEASURED (read from Claude Code's own logs or plan readings), DERIVED (arithmetic on measured figures, shown), UNKNOWN.

> **Corrected 2026-12-11** (Update 1b `corrections.md` item 1, 2; applied and logged in [Update 3](Update%203/README.md)): Pro, Max (most likely 5x) and Ultra were all measured on the owner's account on 7-8 Dec ([Update 1/calibration-by-plan.md](Update%201/calibration-by-plan.md)). The account measured here on 6-7 Dec was account A, the plan before Pro, plan unknown; it is not Ultra (it had no 5-hour window; the Ultra of 8 Dec did). Read "Ultra" on this page as "account A".


## Summary

| Plan (label for `evaluator.py account --plan`) | Plan card value (`tbr.py cards plan`) | Status | One weekly point is worth | Windows reported |
|---|---|---|---|---|
| Free (`free`) | not offered: pick Other | UNKNOWN | UNKNOWN | UNKNOWN |
| Pro (`pro`) | `pro` | UNKNOWN | UNKNOWN | UNKNOWN |
| Max 5x (`max-5x`) | `max`, or Other `max5` | UNKNOWN | UNKNOWN | UNKNOWN |
| Max 20x (`max-20x`) | `max`, or Other `max20` | UNKNOWN | UNKNOWN | UNKNOWN |
| **Ultra (`ultra`)** | not offered: pick Other `ultra` | **MEASURED, 1 account** | **$6.4 to $25.9 list price; median about $12.2 (all lower bounds)**: see RESULTS.md 8, 9, 12 | `seven_day` only, plus a `seven_day_overage_included` sub-window (new, below) |
| Team / Enterprise (`team`) | `team` | UNKNOWN | UNKNOWN | UNKNOWN |
| API key | `unknown` (no plan window) | not applicable | no plan window: gate in dollars or tokens | none |

> **Corrected 2026-12-11** (Update 1b `corrections.md` item 1, 3, 8; applied and logged in [Update 3](Update%203/README.md)): Pro, Max and Ultra are no longer UNKNOWN (measured 7-8 Dec; figures in Update 1 and Update 2). The "Ultra" row is account A, where a weekly point was worth at least $18.1, not $6.4 to $25.9. Max 20x is now called Ultra (renamed 30 Oct 2026; [Update 2](Update%202/README.md)).

## Ultra: what is new here (not in RESULTS.md)

All from `tests/live/evaluator/ultra-cloud-2026-12/` (1,009 readings, 16:38 to 18:52 UTC on 2026-12-06).

1. **Weekly reset time, MEASURED.** Every reading carries the same `seven_day_resets_at` = 1797159600 = **Sunday 2026-12-13 11:00 UTC**. So this account's weekly window resets on Sundays at 11:00 UTC (one window observed; `tbr.py schedule --at auto` already used it, RESULTS.md section 1 shows `RESUME AT 2026-12-13T11:05`).

   > **Corrected 2026-12-11** (Update 1 `open-items.md` item 3; applied and logged in [Update 3](Update%203/README.md)): the weekly reset is not fixed. It read Sunday 11:00 UTC on 2026-12-06 and Thursday 2026-12-17 05:00 UTC from 2026-12-10 on, after two plan changes; read it fresh every time.
2. **A second weekly sub-window, MEASURED, undocumented until now.** 19 readings (harness and bench sources) also carried `seven_day_overage_included_pct`, with the same reset time and status `allowed`:

   | Time (UTC) | `seven_day_pct` | `seven_day_overage_included_pct` |
   |---|---|---|
   | 17:22 | 12 | 5 |
   | 18:39 | 21 | 8 |
   | 18:40 | 21 | 9 |

   Over the same stretch the main weekly reading moved 9 points and this one 3 to 4 (DERIVED: about 0.33 to 0.44 of the main rate, n = 3 distinct pairs, whole percents, so very uncertain). Overage (extra usage) was `rejected` and not in use, so what this sub-window counts is UNKNOWN; it is not the overage itself. The skill records any window by name (EVALUATOR.md section 8) but does not yet gate on this one.

   > **Corrected 2026-12-11** (Update 1b `corrections.md` item 16; applied and logged in [Update 3](Update%203/README.md)): this ratio held on account A only. On account E (10-11 Dec) the same window rose 1.37 times as fast as the weekly one and reached 101 % (`rejected`); it is most likely the weekly Fable limit.
3. **Whole weekly window in list-price dollars, DERIVED.** 100 points x the measured range per point:
   - lowest measured point ($6.4): at least about **$640**;
   - median ($12.17): about **$1,220**;
   - Sonnet 5.5 low-effort agentic work ($25.75 to $25.88 a point after the compaction correction in RESULTS.md section 9): about **$2,600** (section 8's $2,400 used the point before that correction).
   All are lower bounds, because other usage on the account (RESULTS.md section 9) made points look cheaper. The spread is mostly the work mix: the same point is worth more dollars of cheap Sonnet-low work than of Fable work.

   > **Corrected 2026-12-11** (Update 1b `corrections.md` item 4; applied and logged in [Update 3](Update%203/README.md)): on account A the whole week was worth at least about $1,810 (100 x $18.1); the $640 figure rests on the understated $6.4 point.
4. **Per request limits, MEASURED** (already in RESULTS.md section 8, repeated as one line for the table): every current model reported a 1,000,000-token context window and 128,000 output tokens. A Claude Code session's fresh-session alerts default to the 1M window for this reason; a 200k chat needs `handover.py threshold --window 200000`.
5. **No 5-hour window** appeared in any of the 1,009 readings.

   > **Corrected 2026-12-11** (Update 1 `open-items.md` item 2; applied and logged in [Update 3](Update%203/README.md)): true for these readings (account A) and the 10-11 Dec bench, but the Compiler probe read an Ultra 5-hour window from 2026-12-07 23:08 to 2026-12-08 04:06 UTC (reset at 04:00). Published rule (Update 2): Ultra has a 5-hour limit only until the account is verified.

## Other plans: how to calibrate (same steps on any account)

Cost: about 1 to 2 points of that account's weekly usage per model calibrated; on a smaller plan a point is smaller, so the same command ends sooner and spends fewer dollars.

1. Label it: `python3 skill/token-budget-runner/scripts/evaluator.py account --plan pro --probe` (or `max-5x`, `max-20x`, `team`, `free`). Also save `plan.name` with the plan card (`tbr.py cards plan`).
2. Keep every other Claude surface on the account idle (phone, other sessions), or record them with `evaluator.py external add` at their turn ends; otherwise every point looks cheaper (RESULTS.md section 9).
3. Calibrate one point per model you use: `evaluator.py calibrate --points 1 --model sonnet --effort low --workload agentic --workers 8`, then the same with `--model opus`, `haiku`, `fable`. Calibrating per model is the only way to learn how the plan weighs models; it was not done on Ultra either.
4. Check the windows reported: Pro and Max may report a 5-hour window that Ultra did not; the evaluator measures each window under its own name.
5. Export and compare: `evaluator.py export --to ~/token-data --label pro-laptop --git`, then `evaluator.py compare --by plan --data ~/token-data`.
6. Put the result in this folder's `plans.json` (status `measured`, the label, n, date) and in a new `tests/live/evaluator/<label>-<yyyy-mm>/` export, so the repository gains the plan without duplicating the raw data.

Until a plan is calibrated, the skill shows dollars as a weekly-% range labelled ESTIMATED from the Ultra priors (`units.py`), and one `/usage` or Settings > Usage reading on the user's own account replaces it. Treat any Ultra prior on another plan as wrong in size; only the method carries over.
