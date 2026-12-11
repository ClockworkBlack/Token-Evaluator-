# Update 3 (11 Dec 2026): corrections applied, and the log of each one

Compiled 2026-12-11 21:20 UTC on branch `claude/tender-brahmagupta-vrjbk7`, at the owner's request: "Make all corrections according to what's in our update folders and log these permanently", and "Note that Haiku Ultra rate wasn't measured rather than showing it as Sonnet".

This page is the permanent record. Each corrected place also carries a short "Corrected 2026-12-11" note that points here, and the original wording is kept in the note or quoted, so nothing is silently rewritten. The git commit that carries these changes is the one whose message starts "Corrections from the update folders".

Sources: [Update 1b/corrections.md](../Update%201b/corrections.md) (17 items), [Update 1/open-items.md](../Update%201/open-items.md) items 1-4 and 7 (corrections to the base folder), and the owner's Haiku instruction.

## The owner's instruction: Haiku's plan rate was never measured

| What it said | Where | Now | How it was fixed |
|---|---|---|---|
| Haiku's plan usage % used Sonnet's dollars a point (ESTIMATED) | `work/hardest-evals/charts/make_plan_data.py` (all six plan heatmaps), `make_ultra_charts.py` (Ultra dots and labels, Ultra per 1M tokens chart), `updates in repo/Update 2/README.md` (rate table and text) | **Haiku 5.5: "not measured"**. No Haiku % is drawn anywhere; the Haiku columns are gone from the heatmaps, and the Ultra charts print "Ultra %: not measured" next to Haiku's price | Haiku removed from every plan-rate table; charts redrawn with the skill's `charts.py` |

## Update 1b corrections.md, item by item

| # | Correction | Status | What changed, where |
|---|---|---|---|
| 1 | Pro, Max and Ultra are measured (not UNKNOWN) | Applied as notes | `updates in repo/calibration-by-plan.md` (top and summary table), `updates in repo/plans.json` (`corrections_2026_12_11`), `RESULTS.md` "What is still untested" |
| 2 | The account of 6-7 Dec is account A (plan before Pro, plan unknown), not Ultra | Applied | `RESULTS.md` sections 8 and 12; `docs/plans.md` (heading renamed "Account A, the plan before Pro"); `skill/token-budget-runner/defaults/measured.json` `about`; base `calibration-by-plan.md` and `plans.json` |
| 3 | On account A a weekly point was worth at least $18.1, not $6.4-12.6 | Applied as text; **gate figures kept on purpose** | `RESULTS.md` section 12; `measured.json` (`corrections`, `weekly_usd_per_point.note`, new `corrected_account_a_at_least: 18.1`). The gate's `low` $6.40 / `typical` $9.00 stay: Update 1 open-items item 5 says "until resolved the gate's low figure ($6.40) stays the safe one", and Update 1b open-items item 2 holds the prior change until the owner names the plans. A higher figure would make every gate predict less usage. |
| 4 | Whole week on account A at least about $1,810 (not $640-2,600) | Applied as a note | base `calibration-by-plan.md` item 3; `plans.json` |
| 5 | $27.2 a point is not an upper bound (0.1 cache-read weight; Sonnet and Opus read at 0.05; 3 points) | Applied | `docs/plans.md` |
| 6 | Max and Ultra dollars a point possibly up to about half too high | Applied | Ultra charts (`make_ultra_charts.py`): Sonnet and Opus Ultra % now drawn as a **range from the derived figure up to 2x** (new `low2`/`high2` range in `charts.py` `line_dot`); plan heatmaps (`make_plan_data.py`) say their Sonnet and Opus cells are lower bounds, true % up to 2x. Re-pricing the Compiler spans (Update 1b open-items item 3) needs that repository's logs and is still open. |
| 7 | A week of Pro work takes about 6 five-hour windows, not 3 to 4 | Applied | `docs/plans.md` |
| 8 | Max 5x / 20x were drawn as Pro x 5 and x 20 | Already fixed before this update | `make_plan_data.py` uses the measured Max rows (Update 2); Max 20x is now called Ultra |
| 9 | "Ultra week" at $9.00 a point was account A's low figure | Already fixed before this update | superseded by $20.8 (Sonnet) and $25.6 (Opus), Update 2 |
| 10 | Input text is about 2.2 characters a token (not 2.78; 3.5 when reading a handover) | Applied in the skill | `token_counter.py` new `BUILTIN_INPUT_CHARS_PER_TOKEN` (2.2; JSON 2.02, prose 2.68); `tbr.py estimate --context-chars/--context-file` uses it (2.78 stays the output reply rate for `textrate`); `handover.py` handover read size 3.5 to 2.2; `references/measuring.md`, `EVALUATOR.md`, `RESULTS.md` section 9; `tests/apps/apps_sim.py` now expects "27,800 characters at 2.20 ... 12,636 tokens". Old test-builder scripts under `tests/tier3-*`, `tests/tier4-*` and `work/harder-evals` keep 2.78 in their printed size estimates: they are records of how those suites were sized, not used by the skill. |
| 11 | Max effort's accuracy gain depends on the task (not "none") | Applied | `measured.json` `effort`; `defaults/routing.json`; `README.md`; `RESULTS.md` section 12 |
| 12 | 600 of 600 token totals should read 569 of 569 | Not applicable here | the statement is on branch `claude/eager-galileo-9g5zpo` (`summary.md`), not on this branch; fix it there when merging |
| 13 | "16 of 18 Fable calls refused" should read all 17 shared-run calls | Already fixed before this update | `cost_per_pass_hard.json` and RESULTS.md section 14 say 17 |
| 14 | The handover chain reached resume 27, not 21 | Applied as a note | base `session-and-platform-findings.md` |
| 15 | The depth-8 refusal was seen live, not only documented | Applied as a note | base `session-and-platform-findings.md` |
| 16 | The overage-included window's 0.33-0.44 ratio holds on account A only (1.37x and 101 % on account E) | Applied as notes | base `calibration-by-plan.md` item 2; `plans.json` |
| 17 | Three branches number a RESULTS.md section 14 | Open, merge-time | this branch's section 14 is "Hardest suites"; renumber when the branches are merged (owner's merge order, Update 1b open-items item 9) |

## Update 1 open-items.md: corrections to the base folder

| # | Correction | Status |
|---|---|---|
| 1 | "Only one account has been measured" is out of date | Applied (same as item 1 above) |
| 2 | "No 5-hour window on Ultra": the Compiler probe read one on 7-8 Dec | Applied as a note in base `calibration-by-plan.md` item 5 (published rule: only before verification, Update 2) |
| 3 | The weekly reset is not fixed; `tbr.py schedule --at auto` must read it fresh | Note in base `calibration-by-plan.md` item 1. Code checked: `tbr.py schedule --at auto` calls `token_counter.read_limits` for the newest reading each time and reuses nothing, so no code change was needed |
| 4 | `seven_day_overage_included` is most likely the weekly Fable limit | Applied in the item-16 note |
| 7 | Max 5x / 20x charts were Pro x 5 and x 20 | Already fixed (item 8 above) |

## Checks after the changes

- `skill/token-budget-runner/scripts/selftest.py`: 178 passed, 0 failed; `selftest_charts.py`: 165 passed, 0 failed.
- `tests/apps/apps_sim.py` (packaged skill): 24 of 24 steps passed, after `tools/build_dist.py`.
- Charts re-rendered: `work/hardest-evals/charts/plan-usage/usage-*.html` (8 heatmaps) and `work/hardest-evals/charts/ultra-usage/price-and-ultra-usage.html` (26 charts); checked in a browser, no console errors, no horizontal scroll at phone width.

## Still open (not corrections: they need new measurements or the owner)

- Name the plans of account A, the 7 Dec Max session and account E (Update 1b open-items item 1); then move the gate priors (item 2).
- Re-price the Compiler spans with the right cache-read weights (item 3): that would turn the Sonnet and Opus "up to 2x" ranges into single figures.
- Measure Haiku on any plan (Update 1 open-items item 12), so Haiku % can be shown at all.
