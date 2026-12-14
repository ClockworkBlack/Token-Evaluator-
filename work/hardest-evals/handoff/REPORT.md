# Evaluation report: Hardest evaluation suites (tier4 ladders)

Mode: go. Written 2026-12-11T05:38:58+00:00.

| step | state | plan est high | gate expected | gate high | actual | actual / expected | within high | requests (planned) | check |
|---|---|---|---|---|---|---|---|---|---|
| 1 | done | 9 | - | 9 | 1,888,610 | - | - | 6 (?) | passed |
| 2 | done | 22 | - | 22 | 22,628,663 | - | - | 188 (?) | passed |
| 3 | done | 11 | - | - | not measured | - | - | ? (?) | passed |
| 4 | done | 6 | - | - | not measured | - | - | ? (?) | passed |
| 5 | done | 3 | - | 3 | 17,780,116 | - | - | 138 (?) | passed |
| 6 | done | 3 | - | - | not measured | - | - | ? (?) | passed |
| 7 | done | 302 | - | 5 | not measured | - | - | ? (?) | passed |
| 8 | done | 16 | - | 19 | 18,496,253 | - | - | 140 (?) | passed |
| 9 | done | 60 | - | 44 | not measured | - | - | ? (?) | passed |
| 10 | done | 6 | - | - | not measured | - | - | ? (?) | passed |
| 11 | done | 22 | - | - | not measured | - | - | ? (?) | passed |
| 12 | done | 6 | - | - | not measured | - | - | ? (?) | passed |
| 13 | done | 20 | - | - | not measured | - | - | ? (?) | passed |
| 14 | done | 150 | - | 150 | not measured | - | - | ? (?) | passed |

## Each step, estimated against actual
- Step 1: estimated 9, actual 1,888,610 (+20984456%).
- Step 2: estimated 22, actual 22,628,663 (+102857459%).
- Step 3: estimated 11, actual not measured.
- Step 4: estimated 6, actual not measured.
- Step 5: estimated 3, actual 17,780,116 (+592670433%).
- Step 6: estimated 3, actual not measured.
- Step 7: estimated 302, actual not measured.
- Step 8: estimated 16, actual 18,496,253 (+115601481%).
- Step 9: estimated 60, actual not measured.
- Step 10: estimated 6, actual not measured.
- Step 11: estimated 22, actual not measured.
- Step 12: estimated 6, actual not measured.
- Step 13: estimated 20, actual not measured.
- Step 14: estimated 150, actual not measured.

## Precision of the estimates
- No step was both gated with --spent auto and logged done in the same session, so no step estimate can be compared with a measurement.

## Measured spend
- MEASURED from Claude Code's logs: 261,600,248 tokens (28,918,397 weighted), $137.3048 at list price, 1302 requests, in 3 session(s), from init to now. Requests made before the first measurement in a session are not included.
- Total usage: 261,600,248 tokens (28,918,397 weighted); in your display unit (usage_percent): 28.9M tokens — add one /usage reading (units.py calibrate) to see this as a %.

## Time
- Estimated: 19 h 45 min (from the plan's time column).
- Actual: 13 h 51 min, from init to complete.

## Plan usage
- Weekly: not reported by this account
- 5-hour: not reported by this account

## Accuracy of the task
- Steps done: 14 of 14 planned.
- Checks: 14 of 14 passed (each step's own check; it cannot prove the result right beyond what it tests).
- User's verdict: not given yet (`tbr.py report --verdict accepted|partial|rejected`).
