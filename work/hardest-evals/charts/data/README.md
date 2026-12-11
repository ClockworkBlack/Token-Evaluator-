# Data copied from other branches

| File | Source | Collected (UTC) | Copied |
|---|---|---|---|
| `baseline-10x-2026-12-runs.jsonl` | branch `claude/eager-galileo-9g5zpo`, commit `b8fc529` (2026-12-11 19:59:26 UTC), `tests/live/evaluator/baseline-10x-2026-12/runs.jsonl`, unchanged | 2026-12-10 22:01 to 2026-12-11 05:37 | 2026-12-11, for the single-task baseline charts (`../make_baseline_charts.py`) |

That run is `evaluator.py bench` on the ten-task ladder (suite v1 and v2, one task per call): Haiku 5.5, Sonnet 5.5, Opus 5.5 and Fable 5.2 at all five efforts, 3 runs per setting, 600 runs, MEASURED. Levels (set from Haiku-low and Sonnet-medium probes on that branch): L1 sum, L2 sort-words, L3 explain, L4 definition, L5 bugfix, L6 csv-merge, L7 ledger, L8 longest-regex, L9 inventory, L10 sql-engine. Timeout 2400 s, cap $25 a run. When that branch is merged, point here at its own copy instead.
