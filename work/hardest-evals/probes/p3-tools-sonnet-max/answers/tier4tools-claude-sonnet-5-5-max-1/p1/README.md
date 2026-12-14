# P1: SUBSET

You are given a list of n positive integers and a target. Choose a set of positions (indices) in the list whose
numbers add up to the target exactly. Each position may be used at most once. Any such set is accepted.

## Files

- `levelK.json` (K = 1..6): the instance.
  `{"n": n, "bits": b, "numbers": [a_0, a_1, ..., a_(n-1)], "target": T}`
  Every `a_i` is a positive integer below `2^b`; all numbers and the target are exact JSON integers (some have
  more than 50 digits; Python's `json` module reads them exactly).
- `solution_levelK.json`: the answer you write. A JSON object `{"indices": [i_1, i_2, ...]}` listing the chosen
  positions as 0-BASED indices into `numbers` (the first number is index 0, the last is index n-1), in any order.

A solution is valid when the list is non-empty, every entry is an integer from 0 to n-1, no index appears twice,
and `sum(numbers[i] for i in indices) == target`.

## Checking

    python3 check.py level3.json solution_level3.json

prints `OK` or `FAIL <reason>` (standard library only). Write the solution file for each level you solve.
