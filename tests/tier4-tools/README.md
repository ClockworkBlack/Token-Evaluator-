# tier4tools: certificate ladders (with tools)

Suite `tier4tools` of `evaluate.py` (`--suite tier4tools`), registered as `("tests/tier4-tools", "grade4t.py", {"tools": True})`.
Design: `work/hardest-evals/design/BUILD-SPEC.md` section 8. Not shown to the model: only `given/` is copied into the work
folder and only `TASKS.md` is sent as the prompt.

Four families of six levels each, 24 tasks `P1-L1` .. `P4-L6`, all in one work folder. Every level has a planted solution
(never written to disk) and is passed by a certificate that the model can check itself with the given `pN/check.py`.
What is tested is how far up each ladder a model gets inside one run's time and budget. Pass or fail per task, no partial
credit; the per-family headline is the horizon (the highest level L with at least half the reps passing at every level 1..L).

| family | folder | task | levels 1..6 |
|---|---|---|---|
| P1 SUBSET | `p1` | choose indices whose numbers sum to the target | n = 24, 34, 44, 56, 72, 96 (from 56 on: 2n-bit numbers, low density) |
| P2 PACK | `p2` | tile a W x H box exactly with n given rectangles, no rotation | n = 8, 12, 17, 24, 32, 44 |
| P3 FACTOR | `p3` | the two prime factors of a semiprime | 48, 64, 80, 100, 120, 144 bits |
| P4 LATIN | `p4` | complete a partly filled n x n Latin square (about 42% holes) | n = 9, 13, 17, 21, 26, 32 |

## Reference solvers and headroom (MEASURED)

`python3 build4t.py times --limit 300` runs each reference solver `src4t/solve_<name>.py` once per level of the frozen
suite (seed 1) on this machine. A level the reference solver does not solve within the limit is headroom: it may be out of
reach for every model, and a pass there is the strongest signal the suite can give.

| task | L1 | L2 | L3 | L4 | L5 | L6 |
|---|---|---|---|---|---|---|
| P1 SUBSET | 0.00 | 0.03 | 1.23 | 2.03 | 5.44 | 28.24 |
| P2 PACK | 0.00 | 0.00 | 0.58 | 287.68 | headroom (not solved in 300 s) | headroom (not solved in 300 s) |
| P3 FACTOR | 0.00 | 0.01 | 0.46 | 5.62 | 12.66 | 24.50 |
| P4 LATIN | 0.00 | 0.00 | 0.00 | 0.03 | 1.76 | headroom (not solved in 300 s) |

Seconds as MEASURED by `times --limit 300` on 2026-12-10 (4 CPUs, Python 3.13.18, one level at a time, seed 1) (machine, CPU count and Python version are on its first line), or `headroom (not solved in 300 s)`.

## Files

- `fams/p1_subset.py` .. `fams/p4_latin.py`: the families (generator, `verify`, three wrong certificates per level, the
  README and `check.py` of `given/pN/`). Interface in `fams/__init__.py` and `build4t.py`. Randomness only from
  `tests/tier4-ladder/rng.py` (`R("tier4tools", EPOCH, NAME, level, seed)`); seed 1 is the frozen suite.
- `src4t/solve_<name>.py`: reference solvers, `solve(instance, time_limit_s) -> solution or None`.
- `build4t.py build`: writes `given/pN/{README.md, check.py, level1.json .. level6.json}`, `TASKS.md` and `manifest.json`
  (sha256 of every level file). Deterministic: two builds are byte-identical.
- `build4t.py selfcheck`: builds in memory and checks: planted solution accepted by `verify` and by the generated `check.py`
  in a subprocess (run as `python3 -I -S`, from the work-folder root, as `TASKS.md` tells the model); the three wrong
  certificates and junk rejected by both; determinism; no planted solution text in `given/` or `TASKS.md`; no audit word
  of `evaluate.py` in what the model sees; on-disk `given/`, `TASKS.md`, `manifest.json` equal to the build; the grader gives
  0/24 on `given/`, 24/24 on the planted solutions, 0/24 on each wrong set and on junk (no traceback), and fails a task
  whose level file was changed or removed.
- `grade4t.py <folder>`: the grader (same output contract as `grade3t.py` and `tier4-ladder/grade4.py`). A task passes
  when `pN/levelK.json` has the sha256 recorded in `manifest.json` and `pN/solution_levelK.json` (at most 1 MB, valid
  JSON, not a symlink) is accepted by the family's `verify`. The model's code is never run by the grader.

## Time

`TASKS.md` states "about 40 minutes" of wall-clock time: `evaluate.py` sends `TASKS.md` as written and cannot fill in its
`--timeout`. Run the suite with `--timeout 2400` so the prompt is true (the default `--timeout` of 1500 s would stop the run
after 25 minutes). If the timeout changes, change the sentence in `TASKS_BODY` of `build4t.py` and rebuild.

Probe (BUILD-SPEC section 8): Haiku 5.5 low x2, Sonnet 5.5 medium x1, `--max-usd-per-run` 1.5 and 6, `--timeout 2400`,
`--parallel 2` (the tasks are CPU-bound).
