# Step 6: Haiku 5.5 low calibrations and ladder offsets (2026-12-14/15)

All pass counts and costs MEASURED (probe4.py records in the folders named; list price from Claude Code's own result).
Rule (EXPANSION-SPEC 9): 2 tries per family level, passed = at least 1 of 2; h = last family level of the first unbroken
run of passes; OFFSET = max(0, h - 3). Offsets come from Haiku low only, never from a stronger model; nothing was reworded.
Timeout 1,200 s per call (the same as step 7).

| family | family levels run | passes (of 2) | h | OFFSET | ladder L1-L12 = family | folder |
|---|---|---|---|---|---|---|
| COUNT2 | 1-12 | L1-L7 2/2, L8 1/2, L9-L12 0/2 | 8 | 5 | 6-17 | cal-count2-haiku-low, cal-count2-haiku-low-9-12 |
| LOGIC2 | 1-8 | L1-L6 2/2, L7 1/2, L8 0/2 (both L7-L8 misses: 1,200 s timeouts) | 7 | 4 | 5-16 (table top) | cal-logic2-haiku-low |
| SPEC2 | 1-16 | L1-L9 2/2, L10 1/2, L11-L12 2/2, L13-L15 1/2, L16 0/2 | 15 | 12 | 13-20 (L9-L12 left out, below) | cal-spec2-haiku-low, -9-12, -13-16 |

| X segment | ladder levels | passes (of 2) | Haiku low's X horizon | topped? | folder |
|---|---|---|---|---|---|
| UNLOCK X (family 21-24) | 9-12 | X1 2/2, X2 1/2, X3 0/2, X4 1/2 | X2 | no: no `unlock-xb` needed | cal-x-haiku-low |
| GAME X (family 31-34) | 9-12 | X1 1/2, X2 0/2, X3 1/2, X4 2/2 | X1 | no: no `game-xb` needed | cal-x-haiku-low |

Notes.
- COUNT2: OFFSET 5 >= 1, so the duplicate seeds of family level 1 (step 3 amendment 3) are never a scored level.
- COUNT2 L9-L12 misses were 0-of-3 numbers or a reply with no well-formed ANSWER line (outcome kinds `wrong` and `wrong`
  with a format reason; none timed out).
- SPEC2: was topped at L1-L12, so it was extended by its formula (family 13-16 build within R1) and calibrated again;
  Haiku low breaks at family 16. With OFFSET 12, ladder L9-L12 would be family 21-24. Family 20's prompt is 185,517
  characters (MEASURED, seed 1); the x1.35 rule puts family 21-24 at about 250k-610k characters (ESTIMATED), at or past a
  200k-token window at 2.2 characters a token. So `ladder.MANIFEST_TOP["spec2"] = 8` and chain4's spec2 segment is
  L1-L8 (family 13-20) for every setting: a size cap, the same for all. SPEC2 is deferred from step 7 (plan 7a) anyway.
- LOGIC2's table ends at family 16 (12 categories of 12 values), exactly ladder L12 at OFFSET 4.
- UNLOCK X and GAME X are not monotone for Haiku low above its break (GAME X4 2/2 after X2 0/2); the fair protocol stops
  each setting at its first failed level, so this does not change a horizon. Reported in step 9.

Cost (MEASURED list price): COUNT2 $0.232 + $0.189, LOGIC2 $0.330, SPEC2 $0.052 + $0.076 + $0.194, X segments $0.291;
calibrations $1.36. With the v3-cal-2 probe ($1.57, calibration/v3-cal-2/VERDICT.md) step 6 is $2.94.

Step 7 (plan 7a) segments: GAME X (priority 1) and COUNT2 (priority 2) both pass step 6 (they separate Haiku low from
the top and are not topped by it), so the two segments stay as planned.
