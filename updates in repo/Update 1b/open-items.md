# Open items (Update 1)

Only items not already in [../open-items.md](../open-items.md) or RESULTS.md "What is still untested". Each says what we expect, so a result can surprise us.

1. **Name the plans (the owner).** Which plan was account A (to 7 Dec, 20:30 UTC, labelled `ultra` here)? Which Max ran from 21:15 to 23:08 on 7 Dec? Which plan was account E (10–11 Dec)?
   - *Expect:* Max was 5x, as it held 4.7–5.2 times Pro's tokens a point.
   - Write the answers into [plans.json](plans.json).
2. **Fix the priors once item 1 is answered.**
   - `defaults/measured.json` `weekly_usd_per_point` holds account A's understated $6.4–12.6.
   - *Expect:* at least $18 a weekly point on A.
   - Not changed here, because it changes every gate's dollar conversion.
3. **Re-price the Compiler spans with the right cache-read weights** (`token_counter.py` from branch `magical-ritchie`, over the same logs if they still exist).
   - *Expect:* the Max and Ultra dollars a point fall by roughly a third to a half.
   - The points per agent stay as measured.
4. **The Fable-only limit:**
   - after it resets (17 Dec, 05:00 UTC), measure what one point holds on a run with only Fable;
   - check whether Pro and Max have such a limit too.
   - *Expect:* at least $4.69 of Fable usage a point, if the 600-run baseline was on the same account.
5. **`seven_day_overage_included`:** find out what it counts.
   - It rose slower than the weekly window on A and faster on E, and reached 101 % (`rejected`, `using_overage: true`) on E.
   - The skill does not gate on it.
   - *Expect:* it should be gated on as well as the weekly window, because it filled first on E.
6. **Max 20x, Free, Team and Enterprise:** still unmeasured.
   - One wave of known agents with both windows read before and after is enough: about 2 to 5 five-hour points, as in `TOKEN-ALLOCATION.md`.
7. **Fresh-session base per project:** let `handover.py` learn the start size from the first request of each session, instead of the built-in 22,000.
   - *Expect:* about 73,000 for the Compiler repository.
8. **Per-model weekly calibration on an idle account** (also listed in RESULTS.md). The Compiler's per-model figures are for 5-hour windows on a busy lead. *Expect:* Opus about 1.35 times Sonnet's list-price dollars a point, as on the 5-hour window.
9. **Merge order of the five branches** in [unmerged-branches.md](unmerged-branches.md):
   - `magical-ritchie` and `eager-galileo` conflict in `token_counter.py`, `selftest.py` and `dist/`;
   - three of them claim RESULTS.md section 14.
   - The owner decides; after merging, turn the lines in [unmerged-branches.md](unmerged-branches.md) into pointers.
