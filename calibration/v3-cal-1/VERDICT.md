# Suite v3 calibration probe v3-cal-1: verdict (2026-12-14)

All figures MEASURED (runs.csv / summary.md in this folder): Haiku low and Sonnet medium, 3 repeats, the five suite v3 tasks, 30 runs.
Rule (calibration/HANDOFF.md): a task passed by both settings every time, or by neither ever, does not separate and is re-made under a new suite name.

| Level | Task | Haiku low passed (score) | Sonnet medium passed (score) | Verdict |
|---|---|---|---|---|
| 4 | definition-audit | 3/3 (100%) | 3/3 (100%) | does not separate: re-make under a new suite name |
| 5 | bugfix-library | 3/3 (100%) | 3/3 (100%) | does not separate: re-make under a new suite name |
| 4 | definition-audit-notools | 1/3 (70%) | 3/3 (100%) | separates: level MEASURED |
| 5 | bugfix-library-notools | 2/3 (98%) | 3/3 (100%) | separates, narrowly (one check, late_fee_cap, 2/3): level MEASURED |
| 6 | csv-merge-notools | 3/3 (100%) | 3/3 (100%) | does not separate: re-make under a new suite name |

Haiku low's misses on definition-audit-notools were precision misses, not refusals or timeouts: revenue_2026_01 1/3, q1_revenue_usd 1/3,
recognized_usd, credit_notes_usd, revenue_2026_02 and revenue_2026_03 2/3 each (figures exact to the cent).
The tool versions were easier than the no-tools versions for Haiku low: with tools it can compute; without them it must hold the arithmetic.
So the re-made tasks raise size and structure (more rows, more rules, more seeded bugs), not wording, and the no-tools pair is the better separator.

Cost: Haiku low $0.05 for 15 runs, Sonnet medium $1.32 for 15 runs (median list price per run in summary.md).
Next: the three non-separating tasks are re-made in eval-expansion step 3 (builder work) and probed again as v3-cal-2.
