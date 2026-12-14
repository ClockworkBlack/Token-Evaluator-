# P2: PACK

You are given a box and a list of n rectangles. Place every rectangle so that together they tile the box exactly:
nothing sticks out, nothing overlaps, no gap is left. Rectangles may NOT be rotated: rectangle i has width w_i
(along x) and height h_i (along y) exactly as listed.

## Files

- `levelK.json` (K = 1..6): the instance.
  `{"width": W, "height": H, "rects": [[w_0, h_0], [w_1, h_1], ...]}`
  All numbers are positive integers. The box is `[0, W] x [0, H]`, origin at the bottom-left, x to the right, y up.
- `solution_levelK.json`: the answer you write. A JSON list with one entry per rectangle, in the same order as
  `rects`: `[[x_0, y_0], [x_1, y_1], ...]`, where `[x_i, y_i]` is the integer lower-left corner of rectangle i.
  Rectangle i then covers `x_i <= x < x_i + w_i` and `y_i <= y < y_i + h_i`.

A solution is valid when every rectangle is used exactly once with its given w and h, lies inside the box
(`x_i >= 0`, `y_i >= 0`, `x_i + w_i <= W`, `y_i + h_i <= H`), no two rectangles overlap (touching edges is fine),
and the box is fully covered.

## Checking

    python3 check.py level3.json solution_level3.json

prints `OK` or `FAIL <reason>` (standard library only). Write the solution file for each level you solve.
