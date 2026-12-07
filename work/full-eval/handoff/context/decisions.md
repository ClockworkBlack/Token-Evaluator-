
--- 2026-12-07T00:24:29+00:00 ---
Plan (Claude): run evaluate.py for all 14 catalog models, each at the efforts it supports (62 runs per suite), suites tier1 + tier2, 1 rep, results into tests/eval-mass/{tier1,tier2} (resumes: the 20 current-model runs per suite already there are skipped). 2 parallel per suite = 4 total, because other sessions share the plan. Budget: the approved figure, about $41 list price (est. $30 for what remains). Tier A mechanical work, run by script. Fixed first: 'all' efforts now follows each model's supported efforts (opus-4-5: low-high; haiku-4-5: no effort flag).
