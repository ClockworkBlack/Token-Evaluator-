# Handoff: ten-task baseline, what is done and what is left

Written 2026-12-11 when the Fable limit was reached. Branch `claude/eager-galileo-9g5zpo` (pushed; no pull request opened, none was asked for).

## The request

Run the token-budget skill's baseline bench on 10 tasks of varying difficulty (at least 2 extremely hard, at least 2 very simple), on every current Claude model at every effort, at least 3 times each, and record the exact tokens of each run.

## State: the measurement is finished

All **600 runs** (10 tasks x 4 models x 5 efforts x 3 repeats) are saved. Run name `baseline-10x-2026-12`.

| What | Where |
|---|---|
| One row per run, exact tokens (fresh input, cache write, cache read, output, total), requests, pass or fail, fail reason, seconds, list price | `runs.csv` (flat) and `runs.jsonl` (full, with per-model split and plan readings), in this folder |
| Tables: median tokens by task and setting, passes by task and model, every setting, totals by model, runs to read with care | `summary.md`, in this folder |
| The same rows as the bench wrote them | `~/.claude/token-budget-runner/history/bench.jsonl` (this machine only; the copy here is the durable one) |

Charts (`charts/`): `tokens_per_task.html` (interactive; light and dark; table views) holds five sections, also saved as PNGs: `task_glossary.png` (what each task is, with per-model pass bars), `tokens_per_task_by_model.png` (median tokens per task plus a pass column), `pass_map.png` (task x model x effort: runs passed and tokens), `tokens_by_effort_per_task.png` (effort lines with pass strips) and `sources_and_open_work.png` (data cited, related chats and branches, open items). Regenerate the page with `python3 tests/live/evaluator/token_charts.py tests/live/evaluator/baseline-10x-2026-12/runs.jsonl tests/live/evaluator/baseline-10x-2026-12/charts/tokens_per_task.html`.

Numbering note: branch `claude/tender-brahmagupta-vrjbk7` already holds `RESULTS.md` section 14 (tier4 ladders). Write this baseline as section 15 and update the "section 14" references in `EVALUATOR.md` and `bench_suite2.py`; the "What is left" list above says section 14, read it as 15.

Regenerate the three files with: `python3 tests/live/evaluator/bench_report.py baseline-10x-2026-12 tests/live/evaluator/baseline-10x-2026-12`

Totals (MEASURED, Claude Code session logs): 600 runs, 534 passed, 766,787,630 tokens, $610.57 at list price, about 7.6 hours of wall time (22:01Z to 05:37Z, with two container restarts), 55 hours of summed run time over 8 parallel workers.

The ladder: L1 sum, L2 sort-words (very simple, no tools); L3 explain; L4 definition; L5 bugfix; L6 csv-merge; L7 ledger (286 rows); L8 longest-regex (write an engine); L9 inventory (480 events, no tools) and L10 sql-engine (write a SQL engine matching SQLite on 520 queries), the two extreme tasks. Levels were set from probes with Haiku-low and Sonnet-medium (not guessed). Details in `skill/token-budget-runner/EVALUATOR.md` section 3.

## What the numbers say (for the write-up)

- **Pass counts by model x effort** (30 runs each, low / medium / high / xhigh / max):
  haiku 24, 23, 25, 26, 24; sonnet 27, 29, 30, 28, 22; opus 28, 30, 30, 26, 22; fable 30, 30, 30, 27, 23.
- **Failures (66):** 26 wrong answers, 31 timeouts at 40 minutes, 9 replies past the 128,000-token output limit. Wrong answers are Haiku on L4 and L9, Sonnet low on L7, a few singles. Timeouts are all xhigh or max on L8, L9 and L10, and every Fable xhigh/max run of L10 timed out (6 of 6). Timed-out and output-limit runs are failed results with the tokens spent up to the stop: **their token figures are a floor.**
- **Effort changes cost, not only quality.** From low to max the median tokens rise 1.0x on L1, L2 and 1.3x on L4; 2.6x to 12x on L3, L5, L6, L7 and L9; and on L8 7x (Haiku), 61x (Sonnet), 32x (Opus), 11x (Fable). L10 is the odd one: 3.4x Haiku, 19x Sonnet, 1.9x Opus, 0.4x Fable, because max-effort runs of the stronger models hit the 40-minute stop before using more tokens.
- **About 90 to 95% of every run's tokens are cache reads**; output is 3 to 5%; fresh input is a few tokens.
- **Repeat spread:** across all 200 settings, the highest repeat of a setting uses a median 1.2x the tokens of its lowest, and up to 7x at worst (L9).
- **By model (150 runs each):** Haiku 122 passed, 314.5M tokens, $9.70; Sonnet 136, 204.7M, $102.19; Opus 136, 145.7M, $171.46; Fable 140, 101.8M, $327.22 (list price). Haiku spends the most tokens and the least money; Fable spends the fewest tokens and the most money.
- Plan: weekly reading went 8% to 80% over the run.

## Checks that held

- Session-log total equals Claude Code's own total in all 569 runs where Claude Code reported one. The other 31 are the timeouts, which were killed before Claude Code printed a total, so their tokens come from the log alone.
- Effort logged equals effort asked in 600 of 600 runs.
- One run (sql-engine, opus, medium, repeat 3) also used Haiku for a side step; its tokens are split in `by_model` and counted in the total.

## Why the Fable limit matters here

The last plan readings show a separate window `seven_day_overage_included` at 99%, 97%, then 101% with `status: rejected` and `using_overage: true` (2026-12-11 05:36Z), while the plain `seven_day` window read 80%. The bench's guard stopped at 90% on that window, after the 600th run, so **nothing was skipped.** Further work on this account may now bill as extra usage; do not start new live runs without the user's go-ahead.

## What is left (no live runs needed)

1. **Write RESULTS.md section 14**: the ten-task ladder, how the levels were measured (pilot `pilot-1`, probes `probe-2`, `probe-2s`, `probe-3h`, `probe-3s`, `probe-4`, summarised in the commit messages and EVALUATOR.md), and the full-matrix findings above. Label every figure MEASURED. Section 14 is already referenced from `EVALUATOR.md` (line 113) and the `bench_suite2.py` docstring, so the link is dangling until it exists. Put it before "What is still untested".
2. **Rebuild and verify:** `python3 tools/build_dist.py`, then `python3 skill/token-budget-runner/scripts/selftest.py` (183 checks), `selftest_bench.py` (51) and `selftest_load.py` (35); all passed at last run.
3. **Commit and push** to `claude/eager-galileo-9g5zpo`. Commit messages end with the two trailer lines the session gives (Co-Authored-By and Claude-Session). No pull request unless the user asks.
4. **Final report to the user:** where the per-run tokens are (`runs.csv`), the headline table, the 31 timeouts and 9 output-limit stops as floors, and the plan reading.

## Decisions and caveats to keep

- The bench classes "reply passed the model's largest reply" as the run's own failure (`fail_reason: output limit`), not an infra error. Three early rows were moved by hand from `bench_errors.jsonl` into `bench.jsonl` after that change (haiku ledger max, haiku inventory max, sonnet inventory max, repeat 1).
- The sort-words grader is strict: one Haiku xhigh run failed for adding a lead-in word to a "words only" reply. Left as is.
- Timeout was 2400 s and the per-run cap $25 for all 600 runs, so the repeats are comparable. Changing either would break comparison with this run.
- Two container restarts during the run lost in-flight runs only; the bench resumed from the saved rows with the same run name, no duplicates (600 rows, 600 distinct ids).
- Next month: the same command with a new run name, then `evaluator.py compare`.
