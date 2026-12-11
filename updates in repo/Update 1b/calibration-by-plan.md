# Calibration by account type (Update 1, 11 Dec 2026)

**In short:** Pro, Max and Ultra have all been measured. The Compiler repository's sessions of 7 and 8 December switched one account from its earlier plan to Pro, then Max, then Ultra, and read both windows before and after every wave of agents. Free, Team and the API have not been measured. This page replaces the summary table in [../calibration-by-plan.md](../calibration-by-plan.md), which said only one account (labelled Ultra) had been measured.

Labels: **MEASURED** (a plan reading or a count from the logs), **ESTIMATED** (the source's own working), **DERIVED** (arithmetic done here on measured figures, shown), **INFERRED** (a conclusion from several facts, not checked directly). Dollars are list-price usage, not what a plan charges.

## Which account was which

Five periods. Every plan change reset the readings, and earlier figures do not carry over (the Compiler log records this at every switch).

| Period (UTC) | Account (name used here) | Windows reported | Weekly reset | Source |
|---|---|---|---|---|
| to 7 Dec about 20:30 | **A: the plan before Pro.** Token-Evaluator labels it `ultra` | weekly only (no 5-hour window in 1,009 readings), plus `seven_day_overage_included` | Sunday 11:00 (13 Dec) | Token-Evaluator `tests/live/evaluator/ultra-cloud-2026-12/`; Compiler `handoff/2026-12-06-merge/step5/CALIBRATION.md` |
| 7 Dec 20:30–21:15 | **Pro** | 5-hour and weekly | Saturday 22:00 (12 Dec) | Compiler `tbr-step6/handoff/context/decisions.md` 20:31 |
| 7 Dec 21:15–23:08 | **Max** (5x or 20x not stated; the size points to **5x**, below) | 5-hour and weekly | Saturday 22:00 | Compiler `tbr-step6/TOKEN-ALLOCATION.md` rows 1–8 |
| 7 Dec 23:08 – 8 Dec | **Ultra** ("We are now at an Ultra account 0 and 0%") | 5-hour and weekly | Saturday 22:00 | `TOKEN-ALLOCATION.md` rows 9–22 |
| 10–11 Dec | **E: unlabelled** | weekly, `seven_day_overage_included`, and a **Fable-only weekly limit**; no 5-hour window | Thursday 05:00 (17 Dec) | Token-Evaluator branches `claude/eager-galileo-9g5zpo` and `claude/tender-brahmagupta-vrjbk7` |

Compiler paths are on branch `ccr-c51c927a-rdkhdg-merge` (the same files are on `ccr-5756739d`, `ccr-f177fc09` and `ccr-5de7fa6e`), under `handoff/2026-12-06-merge/`.

**Account A is most likely not the Ultra plan (INFERRED).** It reported no 5-hour window, while the Ultra of 8 December did. The weekly cost of one Opus/high agent was similar on both (0.13–0.14 points on A, 0.14 on Ultra), so A was a large plan, but which one is unknown. Read every `ultra` figure in RESULTS.md, `defaults/measured.json` and [../calibration-by-plan.md](../calibration-by-plan.md) as **account A**.

**Token-Evaluator's measurements of 6–7 Dec and the Compiler sessions ran on the same account at the same time (INFERRED, strong):**
- the same weekly reset (13 Dec 11:00 UTC);
- readings that interleave: Token-Evaluator 21–22 % at about 18:40 on 6 Dec, then Compiler 25 % at 21:10; Token-Evaluator 37–41 % from 00:27 to 01:20 on 7 Dec, then Compiler 44 % at 02:25;
- Token-Evaluator's unexplained rise (14 % to 19 % between 17:51 and 18:31 on 6 Dec, with only $8.65 logged on its machine) falls while a Compiler session was logging hundreds of dollars ($791 by 21:12 that day).

So each repository's dollars-per-point figure misses the other's spend. Both are lower bounds, and the higher one wins.

## Dollars and tokens per point

| Plan | Window | Dollars a point | Effective tokens a point | n, label | Source |
|---|---|---|---|---|---|
| Pro | 5-hour | **at least $0.24** (ESTIMATED); about $0.35 ⚠ (DERIVED from notice tokens at Max's $1.82 per 88,000) | about 17,000 *notice* tokens | 1 session, owner's readings | Token-Evaluator main `docs/plans.md`; branch `tender-brahmagupta` `work/hardest-evals/charts/make_plan_data.py` |
| Pro | weekly | **at least $1.48** (ESTIMATED); about $2.1 ⚠ (DERIVED, the same way) | about 0.1M notice tokens | same | same |
| Max | 5-hour | **Opus $1.82, Sonnet $1.32–1.36** ⚠ | Opus about 454,000–463,000 | 5 waves, probe readings | `TOKEN-ALLOCATION.md` rows 1–8; $1.82 DERIVED: rows 2–5 $59.97 over 33 points |
| Max | weekly | **Opus about $12** ⚠ (DERIVED: $59.97 over 5 points; $10–15 with rounding) | Opus about 3.06M (2.55M–3.82M) | 5 points, the first the skill trusted | same, row "all" |
| Ultra | 5-hour | **Sonnet $5.3–5.6, Opus about $7.3–7.6** ⚠ | Sonnet 2.5M–2.64M; Opus 1.83M–1.89M | rows 9–12 | `TOKEN-ALLOCATION.md`; Opus dollars DERIVED (effective tokens × $4/M) |
| Ultra | weekly | **Sonnet about $21, Opus about $26** ⚠ (DERIVED) | Sonnet about 9.8M (7 points); Opus about 6.4M (5 points) | rows 10, 12 | same |
| A (before Pro) | weekly | **at least $18.1** (24 points, real cost readings) | about 6.8M ⚠ | Compiler 7 Dec | Compiler `step5/CALIBRATION.md` |
| A | weekly | $6.4–12.6, one point $24 (n = 5): **too low** (above) | – | Token-Evaluator 6–7 Dec | RESULTS.md 1, 8, 12; `defaults/measured.json` |
| E (unlabelled) | weekly | **at least about $8.7** (DERIVED: $625.75 over 72 points, 600 runs of all four models) | – | 1 long run | branch `eager-galileo` `tests/live/evaluator/baseline-10x-2026-12/runs.jsonl` |
| E | overage-included | about $6.4 (DERIVED: about $569 over 89 points) | – | same | same |
| E | Fable only | **at least $1.42**; at least $4.69 if the 600-run baseline was on the same account (INFERRED) | – | limit hit 11 Dec | branch `tender-brahmagupta` `work/hardest-evals/probes/shared/FABLE-LIMIT.txt` |
| Free, Team, Enterprise | any | UNKNOWN | – | – | – |
| API key | none | no plan window: gate in dollars or tokens | – | – | – |

⚠ **The Compiler's dollar and effective-token figures for Max and Ultra are too high.** `TOKEN-ALLOCATION.md` priced every span as effective tokens × the model's input price, with cache reads weighted 0.1 (for example row 2: 6,271,297 effective × $4/M = $25.08). Claude Code reads Sonnet and Opus cache at 0.05 (RESULTS.md section 1; fixed in the skill on branch `magical-ritchie`), and cache reads are most of these agents' tokens (93.5 % of raw tokens in the 600-run baseline). So the true list price is lower, possibly by up to about half (INFERRED). The figure for account A ($18.1) came from Claude Code's own cost readings and is not affected. The 27.2 dollars a point in `docs/plans.md` is effective-based and not an upper bound.

**Account E's $8.7 a point is also a lower bound (INFERRED).** The hardest-evals task, which ran in the same hours with the same reset time, spent on what was probably the same account. The $8.7 includes the $15.18 of Haiku long-prompt pricing that the baseline's counter missed (branch `eager-galileo`, against Claude Code's own cost).

## Points per agent: the figures to plan with

The Compiler sessions gated on these numbers, not on dollars, because effective-token weights misprice Opus against Sonnet. "Notice tokens" are the count in an agent's completion notice: they measure the agent's context, not its spend (one notice of 206,689 matched its log's cache writes within 0.4 %, while the log read 10.6M raw tokens). The lead's own turns are included in each row.

| Plan | Role (model/effort) | 5-hour points | Weekly points | Source rows |
|---|---|---|---|---|
| A | Opus/high agent | – | 0.13–0.14 | Compiler step 5 and step 6 waves |
| Pro | Opus/high agent (181k–243k notice tokens) | **10–12** | **about 2** | `docs/plans.md` |
| Pro | the lead alone, 23 minutes | 15 | 2 | Compiler decisions.md 20:35–20:58 |
| Max | Opus/high fixer (about 172k) | 1.95 | 0.37 | row 1 |
| Max | Opus/high verifier (about 240k) | 2.4–2.8 | about 0.4 | rows 2–3 |
| Max | Sonnet/medium checker | **1.0** (planned 1.3) | about 0.2 | rows 7–8 |
| Max | the lead alone, 61 requests ($4.34) | 2 | 0 | row 4 |
| Ultra | Sonnet/medium checker | 0.25–0.3 | 0.07–0.08 | rows 9–10 |
| Ultra | Opus/high fixer, verifier or checker | 0.47–0.5 | 0.14 | rows 11–12 |
| Ultra | exam answerer or grader (Opus/high) | about 0.3 | about 0.1 | row 14 |
| Ultra | child session at depth 8 plus its one verifier | about 0.5–1 (ESTIMATED) | – | rows 18–22 |

**On Ultra, Claude Code's limit of 20 agents at once was the binding limit, not the plan** (103 checkers took 21 minutes; rows 10, 12).

## How the plans compare (DERIVED, one session each)

| | Pro | Max | Ultra |
|---|---|---|---|
| Notice tokens a 5-hour point (Opus/high) | about 17,000 | about 88,000 | about 360,000 (INFERRED from 1.86M effective at Max's ratio) |
| Size against Pro, 5-hour window | 1 | **about 5.2** | about 20 |
| Size against Pro, weekly window | 1 | about 4.7 | about 10–12 |
| 5-hour points to one weekly point | about 6 | about 6.6 | about 3.7 |
| A full 5-hour window, in weekly points | about 16–17 | about 15 | about 27 |
| Full 5-hour windows in a week | about 6 | about 6.7 | about 3.7 |

- **Max was most likely Max 5x (INFERRED):** it held 4.7–5.2 times Pro's tokens a point.
- **On Ultra the 5-hour window is about 20 times Pro's, but the week only about 10–12 times (INFERRED, weak: one session each, different work).** Ultra's week therefore fills after about 3.7 full 5-hour windows, against about 6 on Pro and Max.
- **The plan weighs Opus and Sonnet differently from list price,** and the same way on both plans: one 5-hour point bought about 1.35 times as many list-price dollars of Opus as of Sonnet on Max ($1.82 against $1.34) and on Ultra ($7.3–7.6 against $5.3–5.6) (DERIVED; the cache-weight ⚠ above applies to both models).
- **The window that fills first sets the budget.** That was the 5-hour window on Pro; this is already on main (`docs/plans.md`, `binding_window` in `tbr.py`). Main's "a week ... about 3 to 4 windows" on Pro does not match its own readings: 15 % → 97 % of the 5-hour window moved the week 3 % → 16 %, about 6.3 five-hour points a weekly point, so about 6 windows (see [corrections.md](corrections.md)).
- **The Max ×5 and ×20 figures** in branch `tender-brahmagupta`'s `make_plan_data.py` ($1.22 and $4.88 a 5-hour point) are Pro × the plan name. The measured Max ($1.82 Opus, ⚠) replaces them for Max 5x; Max 20x is still unmeasured.

## Windows and limits seen

- **5-hour window:** reported on Pro, Max and Ultra (7–8 Dec); not on A or E. On Ultra it reset at 04:00 UTC on 8 Dec (0 % at 04:06).
- **`seven_day_overage_included`:** seen on A (3 readings, rising 0.33–0.44 times as fast as the weekly window, overage rejected) and on E. On E it first appeared at 23:17 on 10 Dec (12 % while the weekly window read 15 %), **rose about 1.37 times as fast as the weekly window** (89 points against 65), and reached **101 % at 05:36 on 11 Dec with status `rejected` and `using_overage: true`** while the weekly window read 80 %. Status `allowed_warning` appeared once it passed about 79 %. MEASURED, `runs.jsonl` on branch `eager-galileo`. What it counts is still unknown; it is not the same on both accounts.
- **Fable-only weekly limit (E):** all 17 Fable 5.2 calls of the shared run were refused on 11 Dec, about 18:30–19:18 UTC: "You've hit your Fable limit · resets Dec 17, 5am (UTC)". Nothing was charged. Haiku, Sonnet and Opus calls went on working. Not seen on any other account.
- **Weekly reset times:** Sunday 11:00 (A), Saturday 22:00 (Pro, Max and Ultra: the switch to Pro set it, the later switches kept it), Thursday 05:00 (E). So E followed another plan change between 8 and 10 Dec (INFERRED).
- **Readings at 99 %:** on 6 Dec at about 00:17 (account A) agents were stopped at 99 % while still writing, and three of their outputs were left empty (Compiler `handoff/2026-12-05-queue-fold/QUEUE-FOLD.md`). After that the owner's rule was no launch at 95 % or more of either window, and stop by 97 %.
- **Plan readings in Pro cloud containers:** the probe returned no limits, so every Pro figure is the owner's own reading (Settings > Usage).

## Calibrating a new plan

The procedure in [../calibration-by-plan.md](../calibration-by-plan.md) ("Other plans") still holds. The Compiler sessions add four rules:
- calibrate per model;
- gate on points per agent;
- trust a weekly rise only at 5 points or more;
- re-read both windows at every wave boundary.

Sizing a wave on Max: about 1 five-hour point per 86,000 notice tokens of expected agent context (`TOKEN-ALLOCATION.md`, "What row 2 shows").
