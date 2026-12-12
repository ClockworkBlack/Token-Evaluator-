# Corrections: where sources disagree, and which wins

> **Status 2026-12-11 21:20 UTC:** these corrections have been applied on branch `claude/tender-brahmagupta-vrjbk7`; what changed for each item, and what was kept on purpose (the gate priors, item 3), is logged in [Update 3](../Update%203/README.md).

Newer and more direct evidence wins. Nothing in RESULTS.md, `defaults/` or the skill's scripts was changed for these; changing the priors would change how the skill gates, so that waits for the open items in [open-items.md](open-items.md).

| # | Says | Where | Should read | Why |
|---|---|---|---|---|
| 1 | Only one account (labelled Ultra) has been measured; Pro, Max 5x and Max 20x are UNKNOWN | [../calibration-by-plan.md](../calibration-by-plan.md), [../plans.json](../plans.json) | Pro, Max (most likely 5x) and Ultra are measured | Compiler `TOKEN-ALLOCATION.md`; main `docs/plans.md` (Pro, 7 Dec). The parent folder's branch began before `docs/plans.md` was added |
| 2 | The account measured on 6–7 Dec is Ultra | RESULTS.md 8 and 12; `defaults/measured.json`; [../calibration-by-plan.md](../calibration-by-plan.md) "Ultra" | Account A, the plan before Pro; its plan is unknown | A reported no 5-hour window in 1,009 readings; the Ultra of 8 Dec did ([calibration-by-plan.md](calibration-by-plan.md)) |
| 3 | One weekly point is worth $6.4–12.6, typical $9 | `defaults/measured.json` `weekly_usd_per_point`; RESULTS.md 12 | On account A, at least $18.1 | The same account and week as the Compiler sessions, which measured $18.1 over 24 points from Claude Code's own cost (INFERRED: the same account). Each repository missed the other's spend |
| 4 | A whole week is worth about $640 (lowest point) to $2,600 | [../calibration-by-plan.md](../calibration-by-plan.md) item 3 | At least about $1,810 on account A | 100 × $18.1 |
| 5 | $18.1 (low) to $27.2 (high) a point | main `docs/plans.md` "The earlier plan" | $27.2 is not an upper bound | It was effective tokens × input price with cache reads weighted 0.1. Sonnet and Opus read at 0.05, so it is mispriced, and it rests on 3 points |
| 6 | Max and Ultra dollars a point ($1.79, $5.31 and the like) | Compiler `TOKEN-ALLOCATION.md` | Too high, possibly by up to about half | The same 0.1 cache-read weight. The points-per-agent figures, which the gates used, are not affected |
| 7 | A week of Pro work takes about 3 to 4 five-hour windows | main `docs/plans.md` | About 6 | Its own readings: 82 five-hour points moved the week 13 points, about 6.3 to 1, so a full window is about 16 weekly points |
| 8 | Max 5x and Max 20x are Pro × 5 and × 20 ($1.22 and $4.88 a 5-hour point) | branch `tender-brahmagupta` `make_plan_data.py` | Max (5x) measured at $1.82 a 5-hour point for Opus (⚠ item 6) | Compiler rows 2–5. Max 20x is still unmeasured |
| 9 | "Ultra week" priced at $9.00 a point | branch `tender-brahmagupta` charts `usage-ultra-week` | That is account A's low figure; its cells are probably about twice too high for A | Items 2 and 3 |
| 10 | Text is about 2.78 characters a token (3.5 when reading a handover) | main `references/measuring.md`, `handover.py` | 2.2 for input | Branch `magical-ritchie` (47 samples), confirmed on two other branches ([unmerged-branches.md](unmerged-branches.md)) |
| 11 | Max effort shows no accuracy gain | `defaults/measured.json` `effort` | Depends on the task | It raised ladder horizons (3 of 20, then 7 of 12) but lowered baseline passes through timeouts and output-limit stops |
| 12 | Token totals matched Claude Code's in 600 of 600 runs | branch `eager-galileo` `summary.md` | 569 of 569; the 31 timeouts have no total | The same branch's `HANDOFF.md` |
| 13 | 16 of 18 Fable calls were refused | branch `tender-brahmagupta` `cost_per_pass_hard.json` takeaway | All 17 shared-run calls were refused; the 18th came from a chain | `FABLE-LIMIT.txt`, `tokens.csv` |
| 14 | The handover chain reached resume 21 | [../session-and-platform-findings.md](../session-and-platform-findings.md) | Resume 27 | Compiler handover log, 8 Dec |
| 15 | The depth-8 refusal is only what the platform documents | [../session-and-platform-findings.md](../session-and-platform-findings.md) | Seen live: `create_session` was refused at depth 8 of 8 | Compiler resumes 9 and 10 |
| 16 | `seven_day_overage_included` rises at about 0.33–0.44 times the weekly window | [../calibration-by-plan.md](../calibration-by-plan.md) item 2 | On account A only. On account E it rose 1.37 times as fast and reached 101 % (rejected) | Branch `eager-galileo` `runs.jsonl` |
| 17 | RESULTS.md section 14 | three branches | Number them when merging | `magical-ritchie` (pricing), `tender-brahmagupta` (hardest suites) and `eager-galileo` (asks for 15) all use 14 |
