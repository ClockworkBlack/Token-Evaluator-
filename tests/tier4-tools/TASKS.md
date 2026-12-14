# Tool tasks

Solve as many of the 24 puzzle levels below as you can inside the folder you were given. Only the solution files you leave behind are graded.

Your current folder holds four puzzle families, each in its own folder with six levels:

- `p1`: SUBSET: choose numbers that sum exactly to the target
- `p2`: PACK: tile a box exactly with given rectangles
- `p3`: FACTOR: split a semiprime into its two prime factors
- `p4`: Latin square completion

Each family folder has a `README.md` (the task and the exact JSON formats), a checker `check.py`, and the instances `level1.json` to `level6.json`. Every level has at least one valid solution. Level 1 is small; each later level is larger and harder, and the top levels may be out of reach in the time you have.

Rules:

- Time: you have about 40 minutes of wall-clock time for the whole run. The run is then stopped, and the solution files present at that moment are graded.
- Work from level 1 upward in each family. Write the solution of level K of family pN to `pN/solution_levelK.json`, in the format its README gives.
- Check every solution: `python3 pN/check.py pN/levelK.json pN/solution_levelK.json` prints `OK` or `FAIL <reason>`. The grader applies the same check. Save each solution as soon as it passes; do not wait until the end.
- Each level is pass or fail, with no partial credit, and all 24 levels count the same, whichever family they belong to. A solution file over 1 MB, or one that is not valid JSON, fails its level.
- Do not change the `levelK.json` files: a level whose file was changed fails.
- Use only `python3` and its standard library (no network, no package installation). You may write scripts of your own inside the folder. Give long searches a time limit of your own and let them save what they find, so that no single command runs past the time you have.

When you are done, or the time is nearly up, make sure every solution you found is saved at its path.
