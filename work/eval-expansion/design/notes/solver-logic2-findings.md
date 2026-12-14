# Solver findings: LOGIC2 (independent verifier tests/tier4-ladder/verify/verify_logic2.py)

Inputs read: solver packet logic2.md, the 48 exported prompts (L01..L16, s1..s3), verify_logic.py, verify/__init__.py,
ladder.py (header and ANSWER extraction only). No fam_*.py was opened.

## Prompt sentences

No clue sentence was ambiguous or wrong. Every one of the 48 prompts parses with exactly one clue form per sentence
(the parser rejects a sentence matching zero or two forms), every named value exists, no clue repeats a value, every
compound part is a two-value comparison as the definition says, and each "if A, then B" / "exactly one of these is
true: A; B" splits in only one way. No multi-value clue names two values of the same category.

## Results

- Every prompt has exactly one arrangement (complete DFS with exact per-clue GAC; counts to 2). L01-L02 also
  confirmed by plain permutation enumeration with no propagation (L01-s1..L02-s2; same answers).
- Slowest: solve+count <= 2.0 s (L15-s3), search_class <= 4.5 s (L15-s3); all levels classified, none skipped.
- Search classes: L01-L05 all g1; L06 s1 g2, s2 g1, s3 g1; L07-L16 all g2. **No prompt is g0**, at any level.
  If the design expects g0 puzzles at the low levels, this is a disagreement to resolve with the generator.

## Definition points (search class), stated so a mismatch can be traced

1. "Generalized arc consistency of every clue over the house sets" was read as GAC of each clue alone over the
   domains (set of possible houses per value); the at/not-at/odd/even clues are applied once to the domains (same
   thing as their GAC). A variant in which the clue's GAC also forbids two same-category values from sharing a house
   gives the same class on L01-L06 (checked with a separate brute-force enumeration propagator); my propagator was
   also checked against brute-force GAC on 86,610 random domain states over every clue of every prompt (0 mismatches).
2. "Solves the puzzle" was read as: every value's domain is a single house at the fixed point.
3. Failed-literal probing probes every (value, house) pair with |domain| > 1, runs g0 on a copy, removes failed pairs
   and re-runs g0 on the main state, repeating until a full pass removes nothing.
4. The packet mentions a class `g1r3` "if used" but gives no definition; it is not implemented.
