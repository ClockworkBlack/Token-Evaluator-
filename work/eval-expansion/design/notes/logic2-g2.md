# LOGIC2: g2 share measurement and fallback decision (step 3, builder B)

Rule (EXPANSION-SPEC section 4): measure the share of minimal 7 x 7 and 8 x 8 puzzles that are g2. If fewer than 1 in 40
tries yields g2 at a level, that level demands `g1r3` (g1 needing at least 3 probing rounds) instead.

**Decision: no fallback. Every level from 7 on demands g2.** (`_G2_DECISION` in `fam_logic2.py` is empty.)

## What was measured (MEASURED, `python3 fam_logic2.py measure LEVEL TRIES`)

One try = the generator's build for one sub-seed (random solution, clue pool, one pruning pass), without any class
requirement, then the search class (definitions in the module docstring: g0 = GAC plus naked/hidden singles; g1 = repeated
parallel failed-literal probing; g2 = not g1). Stream `R(tier4, EPOCH, logic2, "g2-measure", level)`, sub-seeds 0 to N-1.

| size (table row) | sigma | tries | g0 | g1 | g2 | g2 share | g1 with >= 3 rounds |
|---|---|---|---|---|---|---|---|
| 7 x 7 (family level 6), shipped budgets | .6 | 80 | 0 | 68 | 12 | 15.0% | 33 |
| 8 x 8 (family level 8), shipped budgets | .6 | 80 | 0 | 51 | 29 | 36.3% | 36 |
| 7 x 7, exact minimality (no search budget) | .6 | 40 | 0 | 35 | 5 | 12.5% | 16 |
| 8 x 8, exact minimality (no search budget) | .6 | 30 | 0 | 19 | 11 | 36.7% | 12 |

Every try met sigma (share of new classes) except 2 of 80 at 7 x 7 and 1 of 80 at 8 x 8; none of the g2 tries failed it.
The shipped budgets (below) change the g2 share by no more than the sampling noise of 30 to 80 tries.

Both shares are far above 1 in 40 (2.5%), so the pre-registered fallback does not trigger. Larger sizes were not
measured separately: the generator rebuilds on the next sub-seed until a g2 puzzle appears (at most 40 sub-seeds), and
seeds 1-3 of every family level 7-16 produced one within 1-5 sub-seeds (`meta["attempts"]`).

## Generation cost (MEASURED, CPU seconds of `generate`, seeds 1-3)

All levels 1-16 generate in under 60 s of CPU on seeds 1-3 (largest about 32 s, at 11 x 11 to 12 x 12). To get there
the pruning pass does not run an unbounded search for every clue: a clue is dropped only when exactly-one-solution is
PROVEN within `PRUNE_BUDGET` search nodes, and is kept when the search ends undecided (listed in `meta["undecided"]`).
A clue is also known to be needed, without search, when a counterexample arrangement (a single swap of two values of one
category, or an alternative found earlier) violates only that clue among those kept. The key is certified unique in every
case; the clue set is minimal except for the listed clues. An earlier version without the budget and without the counterexample shortcut took 56 to 114 s of wall time for one
9 x 8 level (MEASURED on a loaded machine), which is why both exist.

## Ambiguities and the choices made

- Spec 4 limits `X is in house k` clues ("is in house" column). Only `X is in house k` is counted; `X is not in house k`
  is allowed at every level (as in LOGIC). From level 3 on no `X is in house k` appears.
- The values in one clue are always different values of different categories; the two halves of an E or I clue use four
  different values. This is stated in the prompt.
- Search-class rounds: one round tests all open (value, house) pairs in parallel against the domains at the start of the
  round, then applies all removals together. Order independent, so `meta["rounds"]` is well defined.
- "implied by g0 propagation" for the redraw rule is implemented as: the clue holds for every tuple of the current
  g0 domains (entailment), not merely that it narrows nothing.
