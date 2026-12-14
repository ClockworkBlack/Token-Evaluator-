# Solver findings: COUNT2 (independent solver, tests/tier4-ladder/verify/verify_count2.py)

Written from the exported prompts and the solver packet only.

## Prompt wording

No sentence was found ambiguous or wrong. The definitions used, all from the prompt:
LINE = words avoiding every block as consecutive letters (overlaps included);
RING = words avoiding every block in the circular reading (blocks may run across the join w_n -> w_1);
NECKLACE = RING words up to rotation; every count obeys the quota lines ("exactly q times").

## Level variety (observation, not an error)

- `L01-s1.txt` and `L01-s2.txt` are byte-identical (n = 8, letters A, B, forbidden block `AA`).
- `L01-s3.txt` forbids `BB` instead, which is the same problem with A and B swapped.
  So all three L01 seeds have the same answer (`55 | 47 | 8`); L01 gives one data point, not three.
