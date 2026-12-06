# Token evaluator data: ultra-cloud-2026-12

Written by `evaluator.py export` on 2026-12-06T18:55:26+00:00. Plan label: ultra.

- usage_daily.csv: requests and tokens per day, model and effort, from Claude Code's local logs; weighted tokens and list-price dollars as token_counter.py computes them.
- readings.jsonl: every plan reading (percent used and reset time per window).
- bench.jsonl, calibrations.jsonl, tasks.jsonl, account.jsonl: evaluator history.

Compare several machines or plans: `evaluator.py compare --data <this repository>`.
