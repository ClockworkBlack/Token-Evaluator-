# Solver-against-key checks (step 3), MEASURED 2026-12-14

`tools/xcheck.py FAM SOLVER LEVELS SEEDS` generates each instance, gives the full prompt (ladder HEADER + prompt) to the
independent solver, extracts the graded part with `ladder.extract`, and scores it with the family's own `score()`.
`tools/packet.py` cut each solver's packet from the spec (answer, grader, 8.1 and the claims row only).

| family | levels | seeds | agree with key |
|---|---|---|---|
| COUNT2 | 1-16 | 1-3 | 48 of 48 |
| UNLOCK X | family 21-24 (ladder L9-L12) | 1-3 | 12 of 12 |
| GAME X | family 31-34 (ladder L9-L12) | 1-3 | 12 of 12 |
| SPEC2 | 1-16 | 1-3 | 48 of 48 (every hidden test passed; 682 tests at L16) |
| LOGIC2 | 1-16 (answers); 1-7 (search class) | 1-3 | 48 of 48 answers; search class agrees with the generator on 21 of 21 (L1-L5 g1, L6 g2/g1/g1, L7 g2; the table column is a minimum class). Solver alone: 48 of 48 prompts have exactly one arrangement |
