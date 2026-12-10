# Evaluation report: Hardest evaluation suites (tier4 ladders)

Mode: go. Written 2026-12-10T19:34:43+00:00.

| step | state | plan est high | gate expected | gate high | actual | actual / expected | within high | requests (planned) | check |
|---|---|---|---|---|---|---|---|---|---|
| 1 | done | 9 | - | 9 | 1,888,610 | - | - | 6 (?) | passed |
| 2 | done | 22 | - | 22 | 22,628,663 | - | - | 188 (?) | passed |
| 3 | done | 11 | - | - | not measured | - | - | ? (?) | passed |
| 4 | done | 6 | - | - | not measured | - | - | ? (?) | passed |
| 5 | done | 3 | - | 3 | 17,780,116 | - | - | 138 (?) | passed |
| 6 | not started | 3 | - | - | not measured | - | - | ? (?) | - |
| 7 | started | 27 | - | 27 | not measured | - | - | ? (?) | - |
| 8 | done | 16 | - | 19 | 18,496,253 | - | - | 140 (?) | passed |
| 9 | started | 11 | - | 11 | not measured | - | - | ? (?) | - |
| 10 | not started | 6 | - | - | not measured | - | - | ? (?) | - |

## Each step, estimated against actual
- Step 1: estimated 9, actual 1,888,610 (+20984456%).
- Step 2: estimated 22, actual 22,628,663 (+102857459%).
- Step 3: estimated 11, actual not measured.
- Step 4: estimated 6, actual not measured.
- Step 5: estimated 3, actual 17,780,116 (+592670433%).
- Step 6: estimated 3, actual not measured.
- Step 7: estimated 27, actual not measured.
- Step 8: estimated 16, actual 18,496,253 (+115601481%).
- Step 9: estimated 11, actual not measured.
- Step 10: estimated 6, actual not measured.

## Precision of the estimates
- No step was both gated with --spent auto and logged done in the same session, so no step estimate can be compared with a measurement.

## Measured spend
- MEASURED from Claude Code's logs: 87,704,022 tokens (11,477,844 weighted), $44.4636 at list price, 551 requests, in 2 session(s), from init to now. Requests made before the first measurement in a session are not included.
- Total usage: 87,704,022 tokens (11,477,844 weighted); in your display unit (usage_percent): 11.5M tokens — add one /usage reading (units.py calibrate) to see this as a %.

## Time
- Estimated: 4 h 00 min (from the plan's time column).
- Actual: 3 h 47 min, from init to now.

## Plan usage
- Weekly: not reported by this account
- 5-hour: not reported by this account

## Accuracy of the task
- Steps done: 6 of 10 planned.
- Checks: 6 of 6 passed (each step's own check; it cannot prove the result right beyond what it tests).
- User's verdict: not given yet (`tbr.py report --verdict accepted|partial|rejected`).
