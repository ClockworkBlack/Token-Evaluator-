# Grader review (step 3, EXPANSION-SPEC 8.1, 3-6, 10.4)

Reviewer: grader reviewer (opus/high; opened the `fam_*.py` files; wrote no solver). Date 2026-12-14.

## score() against 8.1 and the family sections

| family | Q | 0 <= right <= Q | partial | key value in dict | never raises | tolerance | wrong_kind | verdict |
|---|---|---|---|---|---|---|---|---|
| COUNT2 | 3 | yes | yes (Q = 3) | none (see note 3) | yes | exact integers | per-field labels; `unreadable` | FIXED (1) |
| LOGIC2 | m | yes | yes (Q = m) | none | yes | exact words (case and spaces normalised, as LOGIC) | `unreadable`, `wrong-shape`, `unknown-value`, `single-swap`, `wrong-arrangement` | ok (2) |
| SPEC2 | hidden tests | yes | yes | none (`diag.field_share` only) | yes | exact, types included | `code-error`, `code-timeout`, `wrong-output`, `unreadable` | FIXED (1) |
| UNLOCK (base + X) | 1 | yes | never | none | yes | exact | `near-unlock`, `early-fail` (+ `diag.gates_passed`/`gates`), `out-of-range`, `unreadable` | ok |
| GAME (base + X) | 1 | yes | never | none | yes | exact | tie order `decoy-m1`, `decoy-m2`, `decoy-m3`, `legal-losing`, `illegal`, `unreadable`; `diag.decoy`, `diag.periodic` | ok |

How it was checked: by reading each `score()`; with a fuzz set of 32 malformed answers (None, ints, empty, junk bytes,
5,000-character fields, unbalanced brackets, out-of-range heaps and inputs, equal splits) at levels 1, 4, 8 and the X
levels, where no call raised and `check()` agreed with `right == Q` every time; and with the new C11 and C12 (below).

Fixes (minimal, in the family files; prompts and keys unchanged, so the manifest items do not move):
1. `fam_count2.score`: a reply with three `|` fields of which one is not a whole number (`2022 | 1633 | ?`) was scored
   2 of 3 (`partial`). Section 3 says "each field a whole number ... else unreadable", and 8.1 puts a parser rejection
   under `wrong` / `unreadable`. Now any non-number field makes the whole answer unreadable (0 of 3).
   `fam_spec2.score`: a code block without `transform` was `unreadable`; section 5 says "no `transform` ... wrong_kind
   `code-error`". Now `code-error` (an empty or missing answer stays `unreadable`).
2. LOGIC2 `wrong-shape` (valid JSON, wrong number of houses or values) is a separate label from `unreadable`. Section 4
   names the two conditions apart ("Unreadable or wrong shape: score 0"), both score 0, and 8.1 only needs a kind for a
   `wrong` outcome: accepted. The values of a house may come in any order, as in LOGIC's parser (section 4: "LOGIC's
   tolerant parser"); right == m still holds only for the exact arrangement (m slots per house, m distinct words).
3. COUNT2 `diag.sub_kinds` labels such as `ring-as-line` say that a given number equals another key count. 8.2 itself
   asks for `rel_err`, which gives the key to one of two values from the given number, so the labels add nothing a
   record does not already hold. Records must therefore never be shown to a model; nothing in the plan does.

## Builder deviations (judged)

| deviation | verdict | why |
|---|---|---|
| COUNT2 L1 seeds 1-3 are one problem up to a letter swap | accept | k = 2, Lmax = 2, one block: AB and BA give RING = NECKLACE (redrawn by rule), so only AA or BB remain; R3 forbids reshaping the row. L1 gives one data point; with any OFFSET >= 1 it is never run. Documented in the docstring. |
| SPEC2 "first c characters" instead of "letters" | accept | names may hold spaces; "characters" with "spaces count as characters" is the one exact meaning R2 asks for; the solver read it without trouble. |
| LOGIC2 clue sets minimal except `meta["undecided"]` | accept, with a note for the orchestrator | grading is unaffected (uniqueness proven in every case; C5/C13 count solutions independently). It is a difficulty deviation from "minimal": rep 1 has 0 undecided clues at family levels 1-7 and 9, 1 at 8, 4 at 10 and 11, 2 at 16, but 23 of 95 at 12, 25 of 106 at 13, 52 of 125 at 14 and 26 of 125 at 15. The search-class requirement (g2 from level 7) is still checked on the final clue set, so the stated hardness guard holds. Record it as an amendment (`tbr.py decision`) before step 6 places the window, since an OFFSET of 1-4 puts levels 12-15 on the ladder. |
| GAME X decoy minimums counted over m1-m3 together | accept | 6.2's X2-X4 say "DECOYS >= n" with a decoy defined per misreading; the pre-registered X6 adds "with at least one under each of m1-m3", which only makes sense if X2-X4 count the union. The builder counts distinct moves (a move that is a decoy under two readings counts once): the conservative reading. The solver (`check_x_claims`) uses the same union. |
| UNLOCK X1 prompt >= 1,200 characters | accept | an extra selection rule (by sub-seed, never by model) so that X2-X4, with X4's loop and if/else, can stay within X1 + 150 (6.1). Measured full prompts at X1: 1,568 / 1,649 / 1,615 characters (seeds 1-3), all within 2,471. |

## check4.py additions (10.4)

- C5 now covers COUNT2, LOGIC2 and SPEC2 at levels 1-8 (LOGIC2 and SPEC2 selfchecks one child per level), and calls a
  solver's `search_class(prompt, time_limit=60)` where it has one (LOGIC2): it must agree with `meta["search_class"]`;
  no class within 60 s is a problem only up to family level 6 (10.3). `SOLVER_PENDING` makes a missing solver a note
  instead of a failure; it is empty now that `verify_logic2.py` exists.
- C10, C11, C12 as 10.4; C13 under `--slow` (or `--only C13`). C11 also runs levels 9-12 under `--slow` for the
  families whose manifest goes to 12. C12 also is the `grade-one --json` leg of C1 and C2 (the reference passes, the
  first wrong answer fails, exit code 0/1).
- Perturbed references in C11: COUNT2 each field + 1 (exactly 2 of 3); LOGIC2 the first category's values of houses 1
  and 2 swapped (exactly m - 1); SPEC2 the middle top-level rule dropped (right < Q); UNLOCK each input + 1 mod (R + 1),
  judged also by exec of the prompt's own function (must score 0 at X levels, where one input passes); GAME every legal
  move (up to 80 spread evenly, plus every winning move): right 1 exactly for the key's winning moves. The old families
  have no perturbation rule in 10.4 and get the reference and wrong-answer checks only.
- C13 covers the five 10.3 solvers: COUNT2, LOGIC2, SPEC2 ladder levels 9 up to family level 16 (and the manifest
  top); UNLOCK and GAME L9-L12 with the X claims (passing inputs = 1 and near-unlocks >= 0/3/6/10 and equal to the
  generator's count; one winning move, aperiodic, decoys equal to the generator's union count, X3/X4 conditions). The
  old families' solvers above level 8 (chain4.EXT) are not in C13: 10.3 lists no such claim.
- Not done here (chain4.py is another agent's): C8's fair-protocol upper bound and C9's fair-protocol selftest items.
- C0 and C4 fail until `ladder.py manifest --write` records the new items (count2/logic2/spec2 L1-12, unlock/game
  L9-12); expected.

Mutation tests (each made, run, reverted; files compared byte-equal with the backup afterwards):

| check | mutation | result |
|---|---|---|
| C10 | `fam_game._XSIZE = 7` (X size from family level 7) | FAIL, 12 problems: knobs (5, 36, 3, True), want (6, 50, 3, True) |
| C11 | COUNT2 `score` accepts a number off by 1 | FAIL, 72 problems: perturbed field + 1 right 3 of 3, want exactly 2 |
| C12 | UNLOCK `score` puts the expected input in `diag` | FAIL, 120 problems: the score dict diag/hint holds [8, 1, 0] |
| C12 | GAME `score` puts the clock in `diag` | FAIL, 72 problems: grade-one --json differs between two runs |

## Runs (2026-12-14, 4 CPUs, fresh cache)

- `python3 check4.py`: 2 failed, C0 and C4 only (manifest: changed 0, new 132 not yet written, removed 0, under the
  default Python and 3.11-3.13: the existing items, UNLOCK and GAME L1-L8 included, are byte-identical). C1 312, C2 1,017,
  C5 312 solved independently (13 families, levels 1-8), C9 ok (chain4 selftest 100 passed, as it stands), C10 24 X
  instances, C11 3,501 answers, C12 1,641 replies. Wall 1,409 s.
- `python3 check4.py --slow --only C11,C13`: 0 failed. C11 4,924 answers (levels 1-12 for the five families with
  manifest top 12); C13 96 instances above level 8 solved (COUNT2, LOGIC2, SPEC2 levels 9-16; UNLOCK, GAME L9-L12; all
  claims hold). Wall 703 s.
