# Suite v4 calibration probe v3-cal-2: verdict (2026-12-14)

All figures MEASURED (runs.csv / summary.md in this folder): Haiku low and Sonnet medium, 3 repeats, the three suite v4 re-makes
of the tasks v3-cal-1 found not to separate (definition-audit, bugfix-library, csv-merge-notools), 18 runs.
Rule (calibration/HANDOFF.md): a task passed by both settings every time, or by neither ever, does not separate and is re-made under a new suite name.

| Level | Task | Haiku low passed (mean score) | Sonnet medium passed (mean score) | Verdict |
|---|---|---|---|---|
| 4 | definition-audit-v4 | 3/3 (100%) | 3/3 (100%) | does not separate: still passed by both every time |
| 5 | bugfix-library-v4 | 0/3 (95%) | 3/3 (100%) | separates: level MEASURED |
| 6 | csv-merge-notools-v4 | 0/3 (62%) | 2/3 (95%) | separates: level MEASURED |

Where Haiku low missed:
- bugfix-library-v4: every run fixed 19 or 20 of 21 checks; misses were quarter_keys (passed 1/3) and late_fee_cap (2/3). Near misses on a
  seeded bug each, not a collapse: an accuracy gap, not a time or refusal gap (no timeouts, median 63 s).
- csv-merge-notools-v4: east 0/3, central 1/3, north, south and west 2/3 each; scores 86%, 71%, 29%. Region totals off: precision misses
  in held arithmetic (no tools), as in v3-cal-1. Sonnet medium's one failed run missed only west.

definition-audit-v4 (about 2.5 times the rows and credit notes of definition-audit) is still easy for both settings with tools. The no-tools
form, definition-audit-notools, already separates (v3-cal-1). Re-making the tool form a third time is not in this task's budget:
it is recorded as not separating and left out of the separation tables in step 9, with the open question in the task ledger.

Cost (list price, sum of runs.csv usd): Haiku low $0.15 for 9 runs, Sonnet medium $1.42 for 9 runs; total $1.57.
