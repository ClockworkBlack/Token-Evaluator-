# Calibration by account type: what Update 1 adds

Compiled 2026-12-11 (UTC) from sources retrieved 2026-12-11 20:32 UTC (each source's retrieval time: [README.md](README.md), "Retrieval log"). The base page, [../calibration-by-plan.md](../calibration-by-plan.md) (written 2026-12-11 20:22 UTC on branch `ccr-67329ae2-cwx5pb`), says only one account, labelled Ultra, was measured and that Pro and Max are UNKNOWN. That is no longer true: the Compiler project's sessions measured **Pro, Max and Ultra on the owner's account on 7 and 8 December 2026**, while the plan was changed twice, and this repository's own later runs (10 and 11 December) measured Ultra again and found a Fable-only weekly limit. None of the figures below is in this repository's `main` or in the base folder.

Every row gives the date and UTC time of the readings it rests on. Labels: **MEASURED** (a plan reading, or a count from Claude Code's logs), **ESTIMATED** (worked out from measured figures, shown how), **DERIVED** (arithmetic done here, on figures named in the row). Dollars are list-price usage, not money billed. "Effective" tokens are the skill's weighted tokens (input + 1.25 or 2 x cache writes + 0.1 x cache reads + 5 x output, `token_counter.py --effective`).

## The plan timeline (one account, the owner's)

| When (UTC) | Plan in force | What happened | Source |
|---|---|---|---|
| 2026-12-06 16:38 to 18:52 | labelled Ultra (base page) | 1,009 readings; weekly window only; weekly reset read as Sun 2026-12-13 11:00 | `tests/live/evaluator/ultra-cloud-2026-12/` |
| 2026-12-06 21:10 | "the plan before Pro" | weekly 25 % | Compiler `tbr-step5/handoff/metrics.jsonl` |
| 2026-12-07 14:45 | "the plan before Pro" | weekly 68 % | Compiler `tbr-step6/handoff/REPORT.md` |
| 2026-12-07 about 20:30 | **Pro** | plan changed; 5-hour window seen for the first time | Compiler `TOKEN-ALLOCATION.md`; this repo's `docs/plans.md` |
| 2026-12-07 about 21:15 | **Max** (5x or 20x not recorded) | plan changed; readings started again at 5-hour 1 %, weekly 0 % | `TOKEN-ALLOCATION.md` row 1 |
| 2026-12-07 23:08 | **Ultra** | plan changed; readings started again at 5-hour 0 %, weekly 0 % | `TOKEN-ALLOCATION.md` row 9 |
| 2026-12-08 04:00 | Ultra | the 5-hour window reset (89 % at 03:50, 0 % at 04:06) | `TOKEN-ALLOCATION.md` row 22 |
| 2026-12-10 22:01 | Ultra (bench rows say `unlabelled`) | weekly 8 %; weekly reset now read as **Thu 2026-12-17 05:00** | branch `claude/eager-galileo-9g5zpo`, `tests/live/evaluator/baseline-10x-2026-12/runs.jsonl` |
| 2026-12-11 05:36 | Ultra | weekly 80 %; the second weekly window at 101 %, `rejected`, `using_overage: true` | same file |
| 2026-12-11 (time not logged, before 19:13) | Ultra | "You've hit your Fable limit, resets Dec 17, 5am UTC": 17 Fable calls refused | branch `claude/tender-brahmagupta-vrjbk7`, RESULTS.md section 14 |

Two findings come from the timeline alone:

1. **A plan change started both windows again from 0 %** (MEASURED twice: Max at 2026-12-07 21:15, Ultra at 23:08). So a calibration taken before a plan change does not carry over, and a before/after reading across a change is meaningless (the Compiler step 6 report shows "weekly 68 % before, 20 % after, change -48 points" for exactly this reason).
2. **The weekly reset moved.** Read on 2026-12-06 as Sunday 2026-12-13 11:00 UTC (epoch 1797159600); read on 2026-12-10 22:01 and in all 600 later readings as Thursday 2026-12-17 05:00 UTC (epoch 1797483600). The plan changes of 7 December are the likely cause (ESTIMATED: a new plan starts a new week); the first new week would then have ended 2026-12-10 05:00 if it started then, which the readings cannot show. Read the reset time again after any plan change.

## Pro (MEASURED 2026-12-07, about 20:30 to 21:15 UTC)

Already in this repo: `docs/plans.md` (the 5-hour window binds; 30 % to 66 % to 97 % of the window and 5 % to 11 % to 16 % of the week for four Opus/high agents and a verifier). New here:

| Figure | Value | Kind | From |
|---|---|---|---|
| Tokens a 5-hour point | about 17,000 (completion-notice tokens, not effective) | ESTIMATED | Compiler `TOKEN-ALLOCATION.md` table "Why", resume 17 |
| Tokens a weekly point | about 100,000 (notice tokens) | ESTIMATED | same |
| Dollars a 5-hour point | at least $0.244 | ESTIMATED: $16.33 for 67 window points; agent cost scaled from a $3.23 Opus/high subagent of 163,825 tokens measured 2026-12-11 | branch `claude/tender-brahmagupta-vrjbk7`, `work/hardest-evals/charts/make_plan_data.py` (committed 2026-12-11 20:21 UTC) |
| Dollars a weekly point | at least $1.48 | ESTIMATED: $16.33 for 11 weekly points, same caveat | same |

The notice counts are each agent's context, not its spend (row 2 of `TOKEN-ALLOCATION.md`: a notice of 206,689 against 10.6M raw tokens in the log). Do not compare a notice-based figure with an effective-token figure.

## Max, tier not recorded (MEASURED 2026-12-07 21:15 to 23:07 UTC)

Rows 1 to 8 of Compiler `handoff/2026-12-06-merge/tbr-step6/TOKEN-ALLOCATION.md` (branch `ccr-5de7fa6e-ud0c6z`, last changed 2026-12-08 04:08 UTC). Readings were the probe's (`token_counter.py limits --probe`) from 22:01; row 1's were the owner's.

| Figure | Value | Kind | Readings (UTC, 2026-12-07) |
|---|---|---|---|
| Effective tokens a 5-hour point, Opus/high waves | about 454,000 to 463,000 (whole 5-hour window about 45M to 46M) | ESTIMATED from MEASURED logs | 22:01 to 22:47: 39 % to 72 % |
| Effective tokens a weekly point, Opus waves | about 3.06M (2.55M to 3.82M); the first weekly rise of 5 points | ESTIMATED | 22:01 to 22:47: weekly 6 % to 11 % |
| Effective tokens a 5-hour point, Sonnet/medium waves | about 594,000 to 632,000 | ESTIMATED | 22:57 to 23:07: 76 % to 91 % |
| Dollars a 5-hour point | about $1.79 (Opus), $1.32 to $1.36 (Sonnet) | ESTIMATED | as above |
| Dollars a weekly point, Opus | about $12.2 ($10.2 to $15.3) | DERIVED: 3.06M effective x $4.00 per million effective Opus tokens (row 2+3: $47.21 for 11.80M) | 22:01 to 22:47 |
| Week against 5-hour | one weekly point about 6.6 five-hour points; five full windows about three quarters of the week | ESTIMATED | 22:01 to 22:47 |
| Cost an agent | Opus/high fixer or verifier 1.95 to 2.8 five-hour points, about 0.4 weekly; Sonnet/medium checker about 1.0 five-hour, about 0.2 weekly | ESTIMATED | 21:15 to 23:07 |
| Which window binds | the 5-hour window | MEASURED | whole span |

## Ultra, measured again (2026-12-07 23:08 to 2026-12-08 04:10 UTC, and 2026-12-10 22:01 to 2026-12-11 05:36 UTC)

**From Compiler `TOKEN-ALLOCATION.md` rows 9 to 22** (owner's account, Claude Code cloud sessions, probe readings):

| Figure | Value | Kind | Readings (UTC) |
|---|---|---|---|
| A 5-hour window **was reported** on Ultra | 0 % at 23:08, 89 % at 03:50, reset 04:00 | MEASURED | 2026-12-07 23:08 to 2026-12-08 04:06 |
| Effective tokens a 5-hour point, Sonnet | about 2.5M to 2.64M (window about 264M); about 4 x Max's | ESTIMATED | 2026-12-07 23:08 to 23:43: 0 % to 33 % |
| Effective tokens a 5-hour point, Opus | about 1.83M to 1.89M (rows 11 and 12 together 1.87M) | ESTIMATED | 2026-12-07 23:47 to 2026-12-08 00:11: 33 % to 60 % |
| Effective tokens a weekly point, Sonnet | about 9.8M (9.1M to 10.5M), trusted: 7 points | ESTIMATED | 2026-12-07 23:22 to 23:43: weekly 2 % to 9 % |
| Effective tokens a weekly point, Opus | about 6.4M (5.8M to 7.1M), trusted: 5 points | ESTIMATED | 2026-12-07 23:57 to 2026-12-08 00:11: weekly 11 % to 16 % |
| Dollars a 5-hour point | $5.31 (Sonnet, row 9); about $7.5 (Opus) | ESTIMATED; Opus DERIVED at $4.00 per million effective | as above |
| Dollars a weekly point | about $20.8 (Sonnet, $19.3 to $22.3); about $25.6 (Opus, $23.2 to $28.4) | DERIVED: effective tokens a point x list price per effective token ($2.13 Sonnet from row 9, $4.00 Opus from rows 2 and 3) | as above |
| The plan weighs models unlike the effective-token weights | Opus's weekly price about 1.5 x Sonnet's per effective token; a full 5-hour window is about 26 to 29 weekly points for either model | ESTIMATED | as above |
| Cost an agent | Sonnet/medium checker about 0.25 five-hour and 0.07 weekly points; Opus/high agent about 0.47 to 0.5 five-hour and 0.14 weekly points | ESTIMATED | as above |
| What bound | Claude Code's 20 agents at once, not the plan | MEASURED (103 checkers in 21 minutes) | 2026-12-07 23:22 to 23:43 |

**From this repository's 600-run baseline** (branch `claude/eager-galileo-9g5zpo`, `tests/live/evaluator/baseline-10x-2026-12/`, runs 2026-12-10 22:01 to 2026-12-11 05:37 UTC; 600 plan readings, one per run):

| Figure | Value | Kind | Readings (UTC) |
|---|---|---|---|
| Weekly reading over the run | 8 % to 80 % (72 points) | MEASURED | 2026-12-10 22:01 to 2026-12-11 05:36 |
| Bench spend in that span | $610.57 (Haiku $9.70, Sonnet $102.19, Opus $171.46, Fable $327.22) | MEASURED | same |
| Dollars a weekly point | at least about $8.3 to $8.5 over the whole run; by stretch $6.0 (22:01 to 23:17), $7.3 (to 00:47), $8.0 (to 03:18), $10.0 (to 05:36) | DERIVED, **lower bounds**: other work on the account (the hardest-evals chains of 2026-12-10 and 11) moved the same readings | as stated |
| 5-hour window | not in any of the 600 readings | MEASURED (the bench stores the reading's `limit_type`, always `seven_day`) | whole run |
| Readings out of order | readings minutes apart differ by up to 3 points (for example 58 % at 03:07, 55 % at 03:09, 59 % at 03:09) | MEASURED | 2026-12-11 |

The 7 December Ultra figures ($20.8 to $25.6 a weekly point, one kind of work at a time, nothing else running) and the 10 to 11 December figures ($6 to $10, lower bounds with other work running) are not in conflict: the second set is a floor. The shipped prior in `defaults/measured.json` ($6.40 to $12.60, typical $9.00, updated 2026-12-07) sits between them and was taken on the account the base page calls Ultra on 2026-12-06, before the plan changes. See [open-items.md](open-items.md) item 1.

## Ultra's Fable-only weekly limit (MEASURED 2026-12-10 23:17 to 2026-12-11 05:36 UTC)

The base page found a second weekly window, `seven_day_overage_included`, in 19 readings of 2026-12-06 and could not say what it counts. The baseline's 150 readings that carry it say much more:

| Time (UTC) | `seven_day_pct` | `seven_day_overage_included_pct` | its status |
|---|---|---|---|
| 2026-12-10 22:01 to 23:16 | 8 to 15 | not reported | - |
| 2026-12-10 23:17 | 15 | 12 | allowed |
| 2026-12-11 00:47 | 36 | 41 | allowed |
| 2026-12-11 03:18 | 60 | 75 | allowed |
| 2026-12-11 04:19 | 67 | 79 | **allowed_warning** (first) |
| 2026-12-11 05:27 | 79 | 99 | allowed_warning |
| 2026-12-11 05:36 | 80 | 101 | **rejected**, `using_overage: true` |

- It first appears in the readings at 23:17, when the bench's first Fable runs began; no Fable ran 22:01 to 23:17 (MEASURED from the run rows).
- It rose faster than the main weekly window while the bench ran heavy Fable work (89 points against 65), but slower than it on 2026-12-06 (0.33 to 0.44 of the main rate, base page).
- It reset at the same time as the main window (Thu 2026-12-17 05:00 UTC), the time the refusal message gave for the Fable limit.
- When it passed 100 % its status went to `rejected` and the account switched to extra usage, while the main weekly window stood at 80 %.

So `seven_day_overage_included` is most likely the weekly Fable limit (ESTIMATED from the timing; nothing documents the name). Its size: at least about **$3.5 of Fable list-price usage a point** (DERIVED: $315 of bench Fable runs, by the rows' `usd` field, over 89 points, 23:17 to 05:36; a lower bound, as the hardest-evals chains also ran Fable), so the whole Fable week at least about $350. The hardest-evals session's own bound, at least $1.42 a point (at least $142 of Fable, `make_plan_data.py`), is weaker; use $3.5. A warning status appeared between 75 % (03:18, allowed) and 79 % (04:19).

## Max 5x and Max 20x: the scaled guess, and why it is only a guess

`make_plan_data.py` (2026-12-11 20:21 UTC) draws plan-usage heatmaps for Max 5x and Max 20x as Pro's figures x 5 and x 20, labelled "ESTIMATED from the plan names only". The base page says no plan should be scaled from another, and the measurements agree that a name multiple is not a dollar multiple: Max's 5-hour point held about $1.79 of Opus work against Pro's at least $0.244 (about 7 x, both ESTIMATED, the Pro figure a floor), and Ultra's about $7.5 (about 4 x Max). Use the measured rows above; use the scaled charts only as a picture.

## Not measured yet

Free, Team or Enterprise, Max with its tier recorded, Pro or Max with a Fable-only window, and every plan's weekly reset after a plan change. Procedure: the base page, "Other plans: how to calibrate". Record the plan label and the UTC time of every reading.
