# Open items and corrections found while compiling Update 1

Compiled 2026-12-11 (UTC). Only items that are not already in `../open-items.md` or in any branch's "What is still untested".

## Corrections to the base folder (written 2026-12-11 20:22 UTC)

1. **"Only one account has been measured" is out of date.** Pro, Max and Ultra were measured on the owner's account on 2026-12-07 and 08 (Compiler `TOKEN-ALLOCATION.md`), and Pro is already on this repository's `main` in `docs/plans.md` (commit `97e29ec`, 2026-12-07). The base folder was compiled on a branch that predates `docs/plans.md`. See [calibration-by-plan.md](calibration-by-plan.md).
2. **"No 5-hour window on Ultra"** held for the 2026-12-06 readings and the 2026-12-10 to 11 bench readings, but Compiler's probe read an Ultra 5-hour window from 2026-12-07 23:08 to 2026-12-08 04:06 UTC, including a reset at 04:00. Open: whether the window comes and goes, or whether the bench and the 12-06 readings recorded only the binding window (the bench stores one `limit_type` per reading, always `seven_day`). Next step: one `token_counter.py limits --probe` and a look at the raw headers.
3. **The weekly reset is not fixed.** Sunday 11:00 UTC on 2026-12-06; Thursday 05:00 UTC from 2026-12-10 on, after two plan changes. `tbr.py schedule --at auto` must read it fresh, never reuse an old one.
4. **`seven_day_overage_included` is most likely the weekly Fable limit** (base item 2 said "unknown"). Not proven; confirm with one Fable-only stretch and two readings.

## Conflicts between sources

5. **Three Ultra weekly-point figures disagree:** `docs/plans.md` "earlier plan" $18.1 to $27.2 (written 2026-12-07); `defaults/measured.json` $6.40 to $12.60, typical $9.00 (2026-12-07, readings of 2026-12-06); this folder $20.8 (Sonnet) to $25.6 (Opus) on 2026-12-07/08 with nothing else running, and $6 to $10 (lower bounds) on 2026-12-10/11 with other work running. Also open: whether the account labelled Ultra on 2026-12-06 really was Ultra (Compiler calls the plan before 20:30 on 2026-12-07 only "the plan before Pro"). Until resolved the gate's low figure ($6.40) stays the safe one.
6. **Two `RESULTS.md` section 14s.** Branches `claude/magical-ritchie-mm5f44` (pricing) and `claude/tender-brahmagupta-vrjbk7` (hardest suites) both add a section 14, and `claude/eager-galileo-9g5zpo` plans a section 15 for its baseline. Renumber when they are merged.
7. **Max 5x / 20x charts are Pro x 5 and x 20** (`make_plan_data.py`, 2026-12-11 20:21 UTC). The measured Max point was about 7 x Pro's floor on the 5-hour window. Redraw those charts from the measured Max row once its tier is known.

## Not yet measured

8. **Max's tier** (5x or 20x) for the 2026-12-07 21:15 to 23:07 UTC session: the owner can tell from the billing page. That one fact turns the Max row into either a Max 5x or a Max 20x calibration.
9. **The plan-change reset**: seen twice (2026-12-07 21:15 and 23:08 UTC), both upgrades. A downgrade is unseen.
10. **A Fable-only limit on Pro or Max**: unknown whether one exists.
11. **The Fable-limit warning threshold**: between 75 % and 79 % of the sub-window; one more reading near 75 to 78 % would fix it.
12. **Model weights by the plan**: measured only for Sonnet and Opus on Max and Ultra (Opus about 1.5 x Sonnet per effective token on Ultra's week). Haiku and Fable are unweighted by any quiet measurement.
13. **Duplicate compilation**: branch `claude/eager-brahmagupta-eafxl0` (2026-12-11 20:25 UTC) copied the base folder "as base for Update 1" in another session; compare it with this branch before merging so the two Update 1s are not both kept.
