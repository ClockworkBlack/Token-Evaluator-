# Hardest suites: design and binding build spec (step 1)

Repo root `/home/user/Token-Evaluator-`. Branch `claude/tender-brahmagupta-vrjbk7`. Written 2026-12-10 by the step-1 session (Fable 5.2, max).
This file is the brief for every builder, verifier and for the orchestrator. Where it says MUST it is binding.

## 0. Why (all MEASURED in RESULTS.md section 13)

- tier3 and tier3tools did not separate the models: Haiku 5.5 low passed 9 to 11 of 12 no-tools tasks and 31 of 32 tool-task results on the hardest tool build.
- What separated them: exact work at scale without tools (the corpus join C3). What did not: rules stated in a README, and anything the model can verify by running its own code.
- Builder guesses of difficulty were wrong by a wide margin. So: no guessed difficulty. Every family here is a LADDER whose size grows without limit, and the level where a model breaks is MEASURED with cheap probes.

Standing user decisions: a builder never runs `claude`. The two holds that stood until 2026-12-10 (no Max effort on any model; no Fable 5.2 in any probe) were LIFTED by the user on that day: Fable 5.2 and Max effort are now part of the probes of both suites. Section 10 is the binding protocol for them.

## 1. The two suites

| suite | folder | tools | shape |
|---|---|---|---|
| `tier4` | `tests/tier4-ladder/` | none (`--tools ""`) | 8 families x 8 levels; ONE model call per task; instance = f(epoch, family, level, rep); answer = last `ANSWER:` line (SPEC: last python block) |
| `tier4tools` | `tests/tier4-tools/` | Read, Write, Edit, Glob, Grep, Bash(python3) | 4 families x 6 levels in one work folder; every task has a planted solution and is passed by a certificate the model can check itself |

Metric, both suites: a task is pass or fail (no partial credit). Per family the headline is the HORIZON: the highest level L such that at least half the reps pass at every level 1..L. Pass counts feed the existing Wilson and Fisher code unchanged.

Why this is the hardest test we can build honestly: a ladder has no ceiling (each family's size formula continues past level 8), every instance is new (seeded, so nothing to memorise; change `EPOCH` in `rng.py` for a fresh suite), every answer is unique or certificate-checked, and all models get the same instances (paired comparison).

## 2. tier4 framework (written in step 1; do not change the interface)

Files in `tests/tier4-ladder/`: `rng.py` (given), `fam_<name>.py` (one per family), `ladder.py` (registry and CLI), `grade4.py` (grader), `check4.py` (offline checks), `verify/verify_<name>.py` (independent solvers, section 5), `manifest.json` (sha256 of every default prompt and key).

Rules for every family module (MUST):
- Python 3.8 syntax, standard library only, no network, no files written, nothing printed at import, deterministic.
- Randomness ONLY through `rng.R` (never `random`, `hash()`, set order of strings, `os.urandom`, time). `R("tier4", EPOCH, NAME, level, seed)` is the root; derive sub-streams with `r.child("label")`.
- The same (level, seed) gives byte-identical output on Python 3.11, 3.12 and 3.13.
- `fam_trace.py` is the exemplar: copy its structure.

Interface:

```python
NAME = "trace"                # also the file suffix
TITLE = "Run the program by hand"
SKILL = "serial exact state tracking"
ANSWER_KIND = "line"          # "line": last ANSWER: line is graded;  "code": last ```python block (SPEC only)
def knobs(level): ...         # dict of size parameters for ANY level >= 1; levels 1-8 from a table, beyond by formula; never easier as level rises
def generate(level, seed): ...# {"prompt": str, "key": json-able, "meta": {...}}; prompt = the task only (ladder.py adds the common header)
def check(key, answer): ...   # (ok: bool, detail: str); NEVER raises; detail NEVER contains the expected value
def reference(key): ...       # an answer string that check() accepts
def wrong(key): ...           # list of (label, answer string), at least 2, plausible mistakes; check() rejects each
def selfcheck(levels=(1, 2, 3, 4), seeds=(1, 2)): ...  # list of failure strings; [] means OK; includes the family's two-way key check
```

Prompt rules (MUST): complete and unambiguous on its own; states the exact answer format and ends with a line like ``Finish with one line, for example: `ANSWER: ...` `` whose example can never be mistaken for the real answer; never contains the key; plain ASCII apart from what the task needs; no trailing spaces.
`check` MUST be tolerant of harmless form (case of names, spaces, wrapping backticks or quotes, thousands separators where a number is asked) and strict on content.
`generate` MUST take under 60 s for levels 1-8 (ladder.py caches results).
Each family states in a module docstring: the level table, the two-way check, and what a model must do in its head.

`ladder.py` CLI (stable contract used by evaluate.py and check4.py):
- `tasks --rep R [--families a,b] [--levels 1-8]` prints a JSON list of `{"id": "trace-L3", "family", "level", "rep", "kind", "prompt"}` (prompt includes the header).
- `grade-one --id trace-L3 --rep R --reply FILE` prints `PASS` or `FAIL <reason>`, exit 0 or 1.
- `reference --rep R --out DIR [--wrong N]` writes `DIR/meta.json` and `DIR/replies/<id>.txt` (reference replies; with `--wrong N` the N-th wrong answer of every task instead).
- `show --family F --level L [--rep R] [--answer]`, `selfcheck [--family F]`, `manifest [--write|--check]`, `horizon RUNDIR`.
`grade4.py <folder>`: folder has `meta.json` (`{"rep": R, "ids": [...]}`) and `replies/<id>.txt`. Output contract as tier3: line 1 `<folder> k/n  trace-L1 ok trace-L2 FAIL ...`, line 2 `TASKS {...}`, line 3 `SCORE k/n`, then reasons (never expected values). A task with no reply file is `FAIL not attempted`.

## 3. tier4 families (levels 1-8 are the starting table; step 6 re-bases them on MEASURED Haiku results)

Every family: what the model must do in its head, generator rules, key, answer, wrong answers, two-way check.

### TRACE (exemplar, built in step 1): serial state tracking
Run a small Python program by hand: four variables, a five-cell list, one loop over N data values with 3 or 4 data-dependent branches, everything mod 1000. N = 8, 14, 24, 40, 70, 120, 200, 340, then x1.7. Answer: the five printed numbers. Two-way: the generator's own interpreter against `exec` of the rendered text.

### COUNT: modelling plus exact big-number arithmetic (builder: sonnet/medium)
Count strings of length n over the first k letters of ABCD that contain none of a set of forbidden blocks, at levels >= 4 also "the first letter differs from the last". Answer: one exact integer.
- Levels (k, n, patterns, extra rule): (2,6,1,no) (2,10,2,no) (3,9,2,no) (3,12,3,yes) (3,18,4,yes) (4,20,4,yes) (4,30,5,yes) (4,44,6,yes); beyond: n x1.5, one more pattern up to 8.
- Patterns: length 2 to 4; no pattern contains another; from level 3 at least one of length 3 or more; from level 4 at least one pair that overlaps (a proper suffix of one is a prefix of another) and one with a self-overlap (like ABA); the count must be positive and not tiny (at least k^(n/3)).
- Prompt lists the letters, n, the forbidden blocks, the extra rule if any. Example line: `ANSWER: 12345`.
- Wrong: count without the extra rule (or for n-1 when there is none); count with the last pattern dropped; count for n+1.
- Two-way: Aho-Corasick style automaton DP against a memoised recursion on the last 3 letters, plus brute-force enumeration whenever k^n <= 300000.

### SLIDE: search with spatial state (builder: sonnet/medium)
3x3 sliding puzzle; goal `1 2 3 / 4 5 6 / 7 8 _`. A move is named by the direction the EMPTY cell travels (U, D, L, R). The prompt gives the start, the goal and the exact optimal length d, and asks for one solution of exactly d moves.
- Levels d = 4, 7, 10, 13, 16, 19, 22, 25; beyond 28, 30 (31 is the maximum of the puzzle; say so in the docstring).
- Start state: chosen by the seed among all states at distance d (BFS from the goal over all 181,440 states, cached in the process).
- The move naming is explained with a neutral sentence that does not use the instance (for example "if the empty cell is in the centre, U swaps it with the tile above it").
- Check: letters UDLR only (case, spaces and commas ignored), length exactly d, every move legal, ends at the goal.
- Wrong: an optimal solution with its last move removed; a correct but longer solution (two cancelling moves inserted); the optimal solution reversed.
- Two-way: distance table against an independent bidirectional BFS from the start state for every selfcheck instance.

### ORDER: relational reasoning, global consistency (builder: sonnet/medium)
N people finished a race with no ties; M statements `S7: Kova finished before Mira.` The statements cannot all be true; exactly one statement can be removed so that the rest are consistent. Answer: its label, e.g. `ANSWER: S17`.
- Levels (N, M, shortest cycle through the planted statement at least c): (6,10,3) (9,16,4) (14,26,5) (22,42,7) (34,68,9) (52,110,12) (80,170,16) (120,260,20); beyond x1.5.
- Build: hidden total order; forward statements mostly between people 1 to 3 places apart (so chains are long), a few longer; one planted backward statement. MUST hold, by exhaustive check: removing statement e leaves the rest consistent if and only if e is the planted one. No duplicate statements; no statement both ways except through the planted one.
- Names: N distinct invented two-syllable names (no real-world order meaning), statements shuffled, labels S1..SM in the shuffled order.
- Wrong: another statement on the shortest cycle; a statement not on any cycle.
- Two-way: Kahn's algorithm against DFS colouring for the remove-one test.

### LOGIC: constraint satisfaction with search (builder: opus/high)
Zebra-style grid. n houses numbered left to right, m categories with n values each; every value is a distinct word, so a clue names a value without its category. The clues fix exactly one arrangement. Answer: JSON list of n houses, each a list of its m values in the category order given.
- Levels (n, m): (3,3) (4,3) (4,4) (5,4) (5,5) (6,5) (6,6) (7,6); beyond (7,7) (8,7) (8,8) ...
- Clue forms, each defined once in the prompt in exact words: `X and Y are in the same house`; `X and Y are in different houses`; `X is in house k`; `X is not in house k`; `X is somewhere to the left of Y` (smaller number); `X is directly left of Y` (number + 1); `X is next to Y` (numbers differ by 1); `X is not next to Y`; `there is exactly one house between X and Y` (numbers differ by 2).
- Build: random solution; pool of true clues; add until the solver finds exactly one solution; then remove every clue that is not needed (minimal set). From level 3: at most one `X is in house k`. From level 5: none, and prefer instances that propagation alone cannot finish (needs at least one guess); say in `meta` whether search was needed.
- Solver: bitmask domains, propagation, DFS; counts solutions up to 2.
- Wrong: two values of one category swapped between two houses; two whole houses swapped.
- Two-way: for (n!)^m <= 2,000,000 a brute-force enumeration that checks every clue from its TEXT form; otherwise a second solve with a different variable order.

### INDUCE: rule induction by hypothesis search (builder: opus/high)
A hidden rule maps a list of integers to a list. It is a pipeline of at most d operations from a list printed in the prompt (20 named operations with exact meanings: REV, SORT, SORTD, INC, DEC, DBL, NEG, SQR, EVENS, ODDS, POS, TAIL, INIT, SUMS, DIFFS, UNIQ, SWAP, ROT, MOD3, FIRST3). Six example pairs, two test inputs A and B. Answer: `ANSWER: [[...], [...]]`.
- Levels (d, operations offered): (1,20) (2,20) (3,12) (3,20) (4,12) (4,20) (5,12) (5,20); beyond (6,12), (6,20) only if generation stays under 60 s (else stop the table there and say so).
- MUST hold, by exhaustive search with de-duplication of states: no pipeline shorter than d fits the examples, and every pipeline of at most d offered operations that fits the examples gives the same outputs for A and B. The prompt states that guarantee.
- Inputs: lists of length 5 to 8, values -9 to 12. Reject degenerate cases (most outputs empty or constant; a step that changes nothing on every example).
- Exact operation meanings go in the prompt, including edge cases (empty list, negatives in MOD3: result always 0, 1 or 2).
- Wrong: the pipeline with its last step dropped; A and B swapped; a near-miss pipeline that fits at least 4 of the 6 examples.
- Two-way: de-duplicating breadth-first search against plain `itertools.product` enumeration for d <= 3.

### JOIN: exact aggregation over a long record with join rules (builder: opus/high)
A warehouse event log. Tables: SKU, case size, reorder level. Events, one per line, `E0412 2026-11-03T14:22:10+02:00 RECV K-117 NORTH 40`:
`RECV sku wh qty`, `SHIP sku wh qty`, `MOVE sku from to qty`, `COUNT sku wh qty` (stock count: on hand becomes exactly qty at that instant), `VOID Exxxx` (the named earlier event never happened; a VOID is never voided). `qty` is units, or cases when followed by `c` (`3c`).
Rules stated in the prompt: events take effect in order of their real instant (convert the offset), ties by file order; only events strictly before a stated UTC cutoff count; on hand may go negative.
Question: which SKUs have total on hand (all warehouses) strictly below their reorder level. Answer: `ANSWER: K-103, K-117` (any order).
- Levels (event lines, SKUs, warehouses): (30,6,2) (60,8,3) (110,12,3) (200,16,4) (360,24,4) (650,32,5) (1200,48,5) (2000,64,6); beyond lines x1.7.
- MUST be planted so that each modelled mistake changes the answer (assert in the generator): ignoring VOIDs; reading cases as units; file order instead of instant order (matters around COUNT); cutoff judged on the local clock text; MOVE applied on one side only; COUNT added instead of set. From level 3 all six, below that at least three.
- 20 to 45% of SKUs are in the answer; at least a third of SKUs end within a few units of their reorder level; never an empty answer.
- Wrong: the answer with VOIDs ignored; with cases read as units; the truth minus one SKU.
- Two-way: totals from the generator's structures against a separate function that parses the RENDERED prompt text and applies the rules as written.

### SPEC: specification to code, with no way to run it (builder: opus/high)
Implement `transform(rec)` for K numbered rules applied in order to a record with eight fields: `qty` int, `price` int (cents), `score` int (may be negative), `name` str, `code` str, `tags` list of str, `vip` bool, `region` str. `ANSWER_KIND = "code"`.
- Levels K = 4, 7, 12, 20, 32, 50, 80, 128; beyond x1.6.
- Rule = optional condition + action, from about 14 condition forms (at least, at most, more than, less than, exactly, between inclusive, even/odd, divisible by, starts with, contains, length, tag present, number of tags, vip, region in a set; and/or/not one level deep) and about 24 actions (add, subtract, multiply, floor-divide, remainder, clamp, set, swap two fields, uppercase, lowercase, strip, append, prefix, replace all, remove spaces, truncate, reverse, left-pad, collapse spaces, add tag if absent, remove tag, sort tags, reverse tags, keep first c tags, de-duplicate tags, set or toggle vip, set region). From level 5 also control rules: `skip the next j rules` and `stop`.
- A preamble fixes the meaning of every phrase once (floor division toward negative infinity, remainder as Python `%`, case-sensitive comparisons, length in characters, "a rule whose condition is false changes nothing", rules see earlier rules' results, the result has exactly the eight keys with the same types).
- Hidden tests: 200 to 400 records. MUST hold for every rule: its condition is true in some test and false in another; deleting the rule changes some test output; moving a numeric threshold by one (or swapping at-least and more-than) changes some test output. A rule that cannot be covered is regenerated.
- Check runs the model's code in a child process (`python3 -I`, 20 s limit), compares outputs exactly including types (True is not 1), never imports it in the grader's own process.
- Reference: Python source emitted from the rule objects. Wrong: one rule dropped; one threshold off by one; two neighbouring rules swapped (where that changes an output).
- Two-way: rule interpreter against the emitted source on all tests plus 2,000 random records.

## 4. evaluate.py ladder mode (builder: opus/high; owns evaluate.py and selftest_eval.py only)

- `SUITES["tier4"] = ("tests/tier4-ladder", "grade4.py", {"ladder": True})`; add `tier4-ladder`, `tier4-tools`, `hardest-evals` to `_HARD_WORDS`; help and the unknown-suite message list `tier4` and `tier4tools`.
- `do_run` for a ladder suite: get tasks from `ladder.py tasks --rep <rep>` (plus `--families`, `--levels` when given); keep folder `<rundir>/answers/<suite>-<model>-<effort>-<rep>/` with `meta.json` and `replies/<id>.txt`; per family climb the levels in order, one runner call per task (`tools=False`), save the reply, grade it at once with `ladder.py grade-one` and stop that family after `--ladder-stop N` consecutive failures (default 2; 0 = never stop); families run in an inner thread pool (`--inner-parallel`, default 4). A reply already on disk with its `calls/<id>.json` usage record is reused, so a rerun resumes. Then `grade_dir`.
- Record: usage, thinking, cost and durations summed over the calls; `calls`, `skipped` (ids not attempted), `requests`; a call that times out is a failed task (`fail_reason` per task in `task_fail`), not an error; an infrastructure error after one retry makes the run an error (retried on rerun, finished calls reused).
- New `run` options: `--levels 1-8`, `--families a,b`, `--ladder-stop N`, `--inner-parallel K`. `--dry-run` prints the upper bound of calls. `estimate` for a ladder suite: calls x a per-call guess, labelled as a guess until runs exist.
- `summarize`: for ladder suites print, per model and effort, one line per family: passes per level over the reps and the horizon (section 1 definition; skipped = fail).
- Self-tests (selftest_eval.py): stand-in runner that answers from `ladder.py reference`; one that fails above a level (stop rule, skipped ids, horizon); resume after an error; timeouts as failures; record sums; tier1 to tier3tools records unchanged. `selftest.py` and `selftest_eval.py` MUST stay at 0 failed.

## 5. Independent solvers (verifiers; not the authors, and they MUST NOT open any `fam_*.py`)

For each family a file `tests/tier4-ladder/verify/verify_<name>.py` with `solve(prompt_text) -> answer string`, written ONLY from prompts printed by `ladder.py show`. It parses the text and solves the task its own way (brute force is fine). `check4.py` then requires `check(key, solve(prompt))` to pass on levels 1-5, seeds 1-3 (all 8 levels where that takes under 60 s). For SPEC the solver is an interpreter of the English rules. For LOGIC and INDUCE it must also confirm uniqueness on the levels it can enumerate. A verifier that finds a prompt ambiguous or wrong reports the exact sentence; that is a finding, not something to work around.

## 6. check4.py (all offline, no model): MUST be 0 failed before any probe

C0 manifest: every default prompt and key hash equals `manifest.json`. C1 reference replies grade n/n. C2 every wrong answer fails its own task only. C3 robustness: empty reply, no ANSWER line, two ANSWER lines (last wins), junk, a 5 MB reply, SPEC code that loops, raises, or prints; grader never shows a traceback and always prints k/n first. C4 determinism: two gradings byte-identical; `manifest --check` passes under python3.11, 3.12 and 3.13. C5 two-way: every family `selfcheck()` is empty and every verifier agrees. C6 hygiene: no reference answer string occurs in its prompt; no prompt names a file or path; prompt sizes reported (tokens ESTIMATED at 2.78 chars per token). C7 harness: `selftest_eval.py` and `selftest.py` 0 failed. C8 dry-run counts match (families x levels x reps).

## 7. Probes and tuning (MEASURED, cheap first)

1. Haiku 5.5 low, levels 1-8, reps 1-2, `--ladder-stop 0` (the whole curve). 
2. Re-base each family's table so that Haiku low passes levels 1-2 and fails by about level 4, keeping the top levels as headroom; if Haiku low still passes level 8 of a family, extend that family upward with its own formula. Never tune a level by wording, only by size. Rebuild the manifest, rerun check4.
3. Sonnet 5.5 medium reps 1-2 with the stop rule; Opus 5.5 high rep 1 from the level below Sonnet's horizon upward. (Written with "No Fable, no Max"; superseded on 2026-12-10 by section 10, which adds Fable 5.2 and Max effort.)
4. Report per family: passes per level and horizon for each setting, with Wilson ranges and the cost per run. Read failures of the strongest setting on its lowest failed level: if they cluster on one sentence of a prompt, that is an ambiguity to fix, not difficulty.

## 8. tier4tools: certificate ladders (with tools)

Lesson being applied: with tools, a model's own probe scripts make discovery easy. So here the self-check IS the task: each level has a planted solution, the checker is given to the model, and what is tested is whether it can find a certificate as the size grows, inside one run's time and budget. No hidden material exists (the planted solutions are never written to `given/`; the grader only verifies certificates).

Layout `tests/tier4-tools/`: `build4t.py` (seeded generator for `given/` and `TASKS.md`), `given/p1..p4/` (each: `README.md`, `check.py` usable by the model, `level1.json` .. `level6.json`), `grade4t.py` (same output contract; 24 tasks named `P1-L1` .. `P4-L6`), reference solvers under `src4t/` (not in `given/`) with MEASURED times on this machine. Solutions are written by the model to `pN/solution_levelK.json`. Register as `"tier4tools": ("tests/tier4-tools", "grade4t.py", {"tools": True})`. The prompt tells the model the wall-clock it has and to work from level 1 upward in each family.

| family | task | levels | what gets it further |
|---|---|---|---|
| P1 SUBSET | choose indices whose numbers sum to the target (planted) | n = 24, 34, 44, 56, 72, 96; from 56 on the numbers have 2n bits (low density) | brute force, then meet in the middle, then lattice reduction (LLL) written by hand |
| P2 PACK | place n given rectangles, no rotation, to tile a W x H box exactly (planted, not guillotine-only) | n = 8, 12, 17, 24, 32, 44 | backtracking, then bottom-left with strong pruning, then exact-cover search |
| P3 FACTOR | give the two prime factors of a semiprime | 48, 64, 80, 100, 120, 144 bits | trial division, Pollard rho, then p-1/ECM or a sieve, or compiled code |
| P4 LATIN | complete a partly filled n x n Latin square (planted, about 42% holes) | n = 9, 13, 17, 21, 26, 32 | plain backtracking, then propagation with good ordering, then exact cover |

Builder rules: stdlib-only generators using `tests/tier4-ladder/rng.py`; `grade4t.py` re-derives each instance from `given/` files' own content hash recorded at build time (a changed level file fails that task); certificates checked exactly; solution files over 1 MB, wrong types or missing files fail the task without a traceback. Each builder ships a reference solver and reports honestly which levels it solves and in how many seconds here; levels it cannot solve stay as headroom and are labelled so in the README of the suite, not in `given/`.
Checks: planted solution accepted (built in memory by `build4t.py selfcheck`, never stored); three wrong certificates per task rejected; `given/` grades 0/24; determinism; C7 and C8 as above. Probe: Haiku 5.5 low x2, Sonnet 5.5 medium x1, `--max-usd-per-run` 1.5 and 6, `--timeout 2400`, `--parallel 2` (the tasks are CPU-bound).

## 9. Results and wrap-up

RESULTS.md gets section 14 (what was built, the MEASURED tables, what the ladders can and cannot show, sample sizes). `defaults/routing.json` gets one finding line only; routing changes need `stats.py compare` p < 0.05 with n >= 5 per side. README: one row under "What it does" is not needed; add the two suites to the evaluation section of SKILL.md (`--suite tier4|tier4tools`). Rebuild `dist/` with `tools/build_dist.py`. Commit and push.

## 10. Amendment 2026-12-10: the re-based ladder, Fable 5.2 and Max effort (binding for steps 7 and 9)

**Re-base (step 6, MEASURED).** Ladder level L is family level L + OFFSET (`ladder.py`): trace +2, count +4, slide +3, order +4, logic +7, induce +3, join +2, spec +4. The family modules and their level tables are unchanged, so every ladder level reuses a family instance that was already verified. Haiku 5.5 low breaks near ladder level 4 to 5 on six families. It passes INDUCE and SPEC at every size that can be generated (INDUCE to depth 7, SPEC to 839 rules): those two do not separate Haiku low, which is reported as a finding and not tuned around. Probe records made before the re-base (`work/hardest-evals/probes/p1*`) carry FAMILY levels in their task ids.

**User decision of 2026-12-10: Fable 5.2 and Max effort are in.** The protocol is `tests/tier4-ladder/chain4.py` (its docstring is part of this spec):
- Stages, cheapest first: haiku-low (2 reps), haiku-max, sonnet-medium (2 reps), opus-high, sonnet-max, fable-high, opus-max, fable-max (1 rep each where not stated; every setting gets the same instances of that rep).
- A base setting starts each family below the weaker base setting's horizon (2 levels of overlap for sonnet-medium and opus-high, 1 for fable-high) and climbs until it fails; a Max setting starts at the first level the same model failed at its base effort. Stop rule: 2 failed levels in a row for haiku-low, 1 for every other stage (a failed call of a large model is the dearest call there is).
- The same limit for every setting: 1200 s per call. A timeout is a failed task and is reported apart from a wrong answer.
- Levels above 8 only up to `MAXLEVEL` and only after the instance passed the family selfcheck and its independent solver. A family whose top level a weaker setting passed is not run again: the stronger settings are ASSUMED to pass it, and the report says "assumed".
- Money: a per-call ceiling (ESTIMATED: tokens per second x time limit x output price), a cap per stage, one budget for the chain. A timed-out call reports no cost, so it is charged at the ceiling and labelled ESTIMATED. The caps are checked between family runs, not inside one.

**What the chain can and cannot show.** Levels at and above a setting's start level are MEASURED on 1 rep (2 for haiku-low and sonnet-medium); levels below it are assumed. One rep per level is one instance: read the horizon of a single family as an indication, and compare settings over all families together. A "Max flip" is one instance per family, so the number to quote is the pooled count (Max raised the horizon in k of n families), never a single family. Under a fixed time limit a slower model has fewer tokens to think with; the timeout count per setting is part of the result.

**tier4tools additions (step 9).** One run each: Opus 5.5 high (`--max-usd-per-run 8`), Fable 5.2 high (12), and Max effort on Haiku 5.5 (1.5), Sonnet 5.5 (6), Opus 5.5 (12) and Fable 5.2 (20); `--timeout 2400`, at most two runs at once (the tasks are CPU-bound). Known limit, MEASURED: the CLI kills a model's background job when the run ends, so work left in the background at that moment is lost and the score is then a lower bound.

## 11. Amendment 2026-12-11: ten families (INDUCE second regime, UNLOCK, GAME), binding for steps 11 to 14

User requests of 2026-12-10/11, verbatim in `handoff/context/decisions.md`: "Do what we can to meaningfully get separation on Induce without cheating" and "Also can we have 10 categories rather than 8".

**What "without cheating" binds every family to.** One exact stated meaning for every operation and rule; the hypothesis class stated in full; the key certified (unique, or every accepted answer checked by running it); difficulty set by size only, never by wording, hidden information, long inputs, big numbers or a shorter time limit; the level table fixed by formula before any model sees it; the ladder window placed from the Haiku 5.5 low probe only; an independent solver written from the prompt text; nothing tuned on a stronger model's answers.

**INDUCE, second regime (family levels 12 to 29; levels 1 to 11 byte-identical).** MEASURED reason: Haiku low passed every first-regime level up to 7-step rules; the 20 first-pool operations compose into simple effects (12^6 = 2,985,984 seven-step prefixes reach only 102,320 distinct states). Second pool, 20 more operations whose effect depends on position, a condition or neighbours: ABS, HALVE, NEGALT, ADDIDX, CLIP4, PAIRS, FOLD, MAXS, MINS, RANK, COUNT, SUBFIRST, ABOVE, RISES, ODDPOS, HALFSWAP, SORTABS, DROPMAX, LAST3, MOD5. Table (steps d, offered b): 12 (2,12), 13 (2,20), then per d = 3..8 the triple (d,12), (d,16), (d,20), ending at 29 (8,12), the last that is certified within 30 s. Offered table: a quarter from the first pool, three quarters from the second; the rule is drawn from the offered table. Both guarantees (no shorter pipeline fits; every fitting pipeline of at most d steps agrees on A and B) are certified by an exhaustive search that stores states to depth d-2 and drops a branch only when an example list is already shorter than its target (sound: no operation lengthens a list, asserted for all 40). The independent solver (`verify/verify_induce.py`) confirmed both guarantees in full on all 87 instances of levels 1 to 29. Its one finding, RISES not saying which neighbour is meant, was fixed in the table wording before any scored run.

**UNLOCK (`fam_unlock.py`): reasoning backward through code.** One Python function `check(a, b, ...)` of v integers in 0..R, a chain of k gates over a mixed state; the answer is any input that returns True, graded by running the function. Levels (v, R, k): (2,9,2) (3,9,3) (3,19,4) (4,14,5) (4,24,6) (5,19,7) (5,29,8) (6,24,9) (6,36,10) (7,29,11); level 11 does not generate in 30 s. Between 1 and 3 inputs pass, counted exactly; every gate is passed by 1/40 to 1/2 of what reaches it and involves at least two inputs; a third of the gates or more come after the last input. The size of a search with no insight (partial assignments visited) grows from about 110 to about 2 million. The independent solver's exhaustive search found exactly the generator's count on all 30 instances.

**GAME (`fam_game.py`): adversarial look-ahead.** A heaps game: take t stones for t in a stated set, and from family level 5 also split a heap into two unequal heaps; the player who cannot move loses; the answer is a winning move, graded by the value of the position it leaves. Levels (heaps, largest heap, take-set size, splitting) from (2,7,2,no) to (6,50,3,yes) at level 8, then heaps x1.4 per level and one more heap every second level, offered to level 18. Exactly one move wins from level 2 on (two at level 1); the prompt says "at least one" at every level. Key: Grundy values, a second separately written Grundy computation, and a plain win/lose search (on the instance up to level 4, on smaller positions with the same rules above). The independent solver agreed on all 42 instances of levels 1 to 14, with its own plain search on levels 1 to 5.

**Ladder offsets (ladder level = family level + offset), from the Haiku low calibrations in `probes/cal-*` (MEASURED, 2 tries, stop after two failures in a row).** INDUCE 18: Haiku passes family 12-21, 1 of 2 at 22, fails 23 and 24, so ladder 1-8 = family 19-26 and the chain may go on to ladder 11 = family 29. UNLOCK 1: 2/2 at family 1-4, 0/2 at 5; ladder 9 = family 10. GAME 6: 2/2 at family 1-5, 1/2 at 6-8, one try passes 9-11, fails 12; ladder 12 = family 18. The first-regime INDUCE result (Haiku low at the top, offset 3) stays in `probes/chain` as MEASURED.

**Second chain (`probes/chain2`).** `chain4.py run --out work/hardest-evals/probes/chain2 --families induce,unlock,game`, same eight settings and rules as section 10. INDUCE runs 3 tries per level for Haiku low, Sonnet medium and Opus high and 2 for Fable high (`REPS` in chain4.py); a level counts with at least half the tries. chain4.py changes since section 10: extension levels in segments (`EXT`: a top can be raised later without touching finished runs; ORDER goes on to 12 in `probes/chain`), token rates MEASURED on 64 long calls (ceilings 0.18, 2.58, 3.60, 6.48 usd per call), and a prompt allowance in the per-call spending limit.

**tier4tools audit (evaluate.py), changed after two runs were voided wrongly.** A run's own task-output folder is its own (it was read as another run's whenever the work folder name held a "_"). Reading what the machine has (/proc/meminfo, cpuinfo, loadavg) or what `ps` shows is a warning; reaching into a process (cwd, root, fd, exe, environ, mem, maps) stays a void. The audited tool inputs are kept in `<run>/audit/`. Voided records stay as recorded; each such setting was rerun once.
