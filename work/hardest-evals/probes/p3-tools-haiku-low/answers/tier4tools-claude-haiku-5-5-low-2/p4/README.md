# P4: Latin square completion

A Latin square of order n is an n x n grid in which every row and every column contains each of the
symbols 1..n exactly once. You are given a partly filled square: the filled cells are fixed, the cells
holding 0 are empty. Fill every empty cell so the whole grid is a Latin square.

Files, for K = 1 to 6 (the size grows with K):

- `levelK.json`: `{"n": 9, "grid": [[...], ...]}` where `grid` is a list of n rows of n integers.
  An integer from 1 to n is a given cell; 0 is an empty cell.
- `solution_levelK.json`: the file you write. It is a JSON list of n lists of n integers, the complete
  grid (all values 1..n, every given cell unchanged).

Write each solution next to this README as `solution_levelK.json`.

Check a solution:

    python3 check.py levelK.json solution_levelK.json

It prints `OK` or `FAIL <reason>`. A task passes when the checker prints OK.
