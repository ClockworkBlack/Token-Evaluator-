# Evaluation report: Expand the evaluation suites: fair separation of every model

Mode: go. Written 2026-12-15T09:18:46+00:00.

| step | state | plan est high | gate expected | gate high | actual | actual / expected | within high | requests (planned) | check |
|---|---|---|---|---|---|---|---|---|---|
| 1 | done | 15 | - | - | not measured | - | - | ? (?) | passed |
| 2 | done | 10 | - | 10 | 21,179,922 | - | - | 124 (?) | passed |
| 3 | done | 25 | - | 25 | 153,643,796 | - | - | 755 (?) | passed |
| 4 | done | 0.05 | - | - | not measured | - | - | ? (?) | passed |
| 5 | done | 8 | - | 8 | 4,898,625 | - | - | 32 (?) | passed |
| 6 | done | 4 | - | 8 | not measured | - | - | ? (?) | passed |
| 7 | done | 200 | - | 230 | not measured | - | - | ? (?) | passed |
| 8 | done | 100 | - | 100 | not measured | - | - | ? (?) | passed |
| 9 | done | 15 | - | - | not measured | - | - | ? (?) | passed |

## Each step, estimated against actual
- Step 1: estimated 15, actual not measured.
- Step 2: estimated 10, actual 21,179,922 (+211799120%).
- Step 3: estimated 25, actual 153,643,796 (+614575084%).
- Step 4: estimated 0.05, actual not measured.
- Step 5: estimated 8, actual 4,898,625 (+61232712%).
- Step 6: estimated 4, actual not measured.
- Step 7: estimated 200, actual not measured.
- Step 8: estimated 100, actual not measured.
- Step 9: estimated 15, actual not measured.

## Precision of the estimates
- No step was both gated with --spent auto and logged done in the same session, so no step estimate can be compared with a measurement.

## Measured spend
- MEASURED from Claude Code's logs: 196,813,921 tokens (23,618,525 weighted), $77.3450 at list price, 996 requests, in 5 session(s), from init to now. Requests made before the first measurement in a session are not included.
- Total usage: 196,813,921 tokens (23,618,525 weighted); in your display unit (usage_percent): 23.6M tokens — add one /usage reading (units.py calibrate) to see this as a %.

## Time
- Estimated: 8 h 12 min (from the plan's time column).
- Actual: 13 h 40 min, from init to now.

## Plan usage
- Weekly: not reported by this account
- 5-hour: not reported by this account

## Accuracy of the task
- Steps done: 9 of 9 planned.
- Checks: 9 of 9 passed (each step's own check; it cannot prove the result right beyond what it tests).
- User's verdict: not given yet (`tbr.py report --verdict accepted|partial|rejected`).
