# Handoff: calibrate the suite v3 tasks

Branch `claude/eager-galileo-9g5zpo` (no PR). Last commits: `cfbe62d`, `f415f29`, `4da3334`.
Labels: **MEASURED** = from live runs or offline tests that ran; **ESTIMATED** = not yet measured.

## Why

December baseline (`tests/live/evaluator/baseline-10x-2026-12/`, MEASURED): level 5 `bugfix` was passed in 60 of 60
runs, level 4 `definition` in 51 of 60 (Haiku only at xhigh/max). Neither separates the models, and pass/fail says
nothing about what a failed run got wrong. The user also wants the definition (revenue) task checked for precision,
and versions of levels 4 to 6 without tools.

## What is built (offline only, nothing run live yet)

All in `skill/token-budget-runner/scripts/bench_suite3.py` (suite `v3`), documented in
`skill/token-budget-runner/EVALUATOR.md`, section "Suite v3". All five are `spare`, so `--tasks all` is still the ten
baseline tasks with unchanged hashes.

| Level | Task | Tools | Graded by | Hash |
|---|---|---|---|---|
| 4 | definition-audit | read, search, python3 | 8 figures exact to the cent (265 invoice rows, 26 credit notes, 12-rule dictionary, changelog); the note names which of 21 known mistakes the figures match | `5d2a7b2b90ff` |
| 5 | bugfix-library | read, edit, write, search, python3 | 14 hidden checks: one per each of 11 seeded bugs (2 visible, 9 hidden), visible tests, regression, files intact; graded even after a timeout | `c144ee28ec1f` |
| 4 | definition-audit-notools | none | same 8 figures, planted cases only (66 invoice rows, 17 credit notes) pasted into the prompt | `e247a69986ce` |
| 5 | bugfix-library-notools | none | same 14 checks; the reply's fenced file blocks are put over the buggy package | `0f6ddb6abbe6` |
| 6 | csv-merge-notools | none | csv-merge's own three files; 3 region totals exact to the cent | `2e45294bd972` |

Selectors: `--tasks ladder2` (the ten with the two tool tasks in place of `definition` and `bugfix`),
`--tasks notools` (the three no-tools tasks), and any comma mix of `all`, `ladder2`, `notools` and task names.
Each run row of these tasks also stores `checks`, `score` and `grade_note`; `bench` prints passes per check, and
`tests/live/evaluator/bench_report.py` adds score columns and per-check tables.

Offline status (MEASURED, last run at `4da3334`): `selftest.py` 183/183, `selftest_bench.py` 51/51,
`selftest_bench3.py` 168/168, `selftest_load.py` 35/35. The hashes above and the ten baseline hashes are pinned
in the selftests.

Difficulty and levels of all five: **ESTIMATED**.

## What to do next: the calibration probe

Not started: it needs the user's go-ahead, because the account was on extra usage at the last reading
(2026-12-11 05:36 UTC: seven-day window 80%, `using_overage: true`). The weekly window resets around
**2026-12-17 05:00 UTC**. `bench` stops after any run whose plan reading shows extra usage (by design; do not
bypass it without the user's explicit OK). If the user approves running on extra usage, run it one run at a time
(the same `--run` name resumes).

Plan: Haiku at low and Sonnet at medium, 3 repeats, the five tasks = 30 runs. ESTIMATED cost roughly $2-6 at list
price and about an hour, from baseline medians: ledger (no tools) $0.02 Haiku-low / $0.11 Sonnet-medium a run;
definition and bugfix $0.004-0.075 a run (the v3 tool tasks are bigger, so expect more).

Run each pair of model and effort separately, so the grid is not crossed (from `skill/token-budget-runner/`):

```
python3 scripts/evaluator.py bench --tasks definition-audit,bugfix-library,notools --models haiku  --efforts low    --repeat 3 --run v3-cal-1
python3 scripts/evaluator.py bench --tasks definition-audit,bugfix-library,notools --models sonnet --efforts medium --repeat 3 --run v3-cal-1
```

Rows land in `~/.claude/token-budget-runner/history/bench.jsonl`. Export them as the baseline was
(`tests/live/evaluator/bench_report.py`) into `calibration/v3-cal-1/` here.

How to read the results:
- If a task is passed by both settings every time, or by neither ever, it does not separate. Change it under a
  **new suite name** (never change a task under its old hash), re-pin the hashes in `selftest_bench3.py`, and probe again.
- Otherwise mark its level MEASURED in EVALUATOR.md and `bench_suite3.py` (both say ESTIMATED today), then consider
  the full matrix: 4 models x 5 efforts x 3 repeats x 5 tasks = 300 runs (ESTIMATED several hundred dollars at list
  price; the baseline's `definition` + `bugfix` alone were $26.51 for 120 runs). Ask the user first.
- Use `score` and the per-check tables, not only pass rates: that is the observability the user asked for.

## Other open items

- Write the baseline into `RESULTS.md` as **section 15** (section 14 is taken by branch
  `claude/tender-brahmagupta-vrjbk7`) and fix the "section 14" references in `EVALUATOR.md` and `bench_suite2.py`.
  See `tests/live/evaluator/baseline-10x-2026-12/HANDOFF.md`.
- After any change under `skill/`: `python3 tools/build_dist.py`, then rerun the four selftests.
- Commit trailers: the session's Co-Authored-By line and
  `Claude-Session: https://claude.ai/code/session_01CETHS83Gh5w8TxiGeVG6TC`. No model names elsewhere in commits or code.
