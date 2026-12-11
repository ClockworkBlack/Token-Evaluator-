# Open items found while compiling

Only items not already in RESULTS.md "What is still untested".

1. **Every plan but Ultra.** Calibrate Free, Pro, Max 5x, Max 20x and Team with the steps in [calibration-by-plan.md](calibration-by-plan.md); add each to [plans.json](plans.json).
2. **`seven_day_overage_included`**: what it counts and whether to gate on it. Three distinct readings so far.
3. **Plan card vs evaluator labels differ.** `tbr.py cards plan` offers Pro / Max / Team / API, saving `max5` or `max20` via Other, and has no Ultra or Free option; `evaluator.py account --plan` uses `max-5x`, `max-20x`, `ultra`, `free`. The same account can end up with two spellings. Not changed here; worth one shared list.
4. **`verify-open` ladder against a real failed or pending session**: tested only in simulation.
5. **Chat / Cowork paths in the real apps**: `handover.py context` and `cleanup --manual` were tested on the command line only.
6. **Scheduled task that starts a fresh session** (`create_trigger` with `create_new_session_on_fire`) as a way past the depth limit: untested idea; try it from a new session and record `handover.py depth --trigger-result works|refused`.
7. **Whether `lineage.limit` ever differs from 8** on other accounts or plans.
