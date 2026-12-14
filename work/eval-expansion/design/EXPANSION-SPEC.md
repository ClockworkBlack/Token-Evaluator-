# Eval expansion: design spec (step 2)

Repo root `/home/user/Token-Evaluator-`. Branch `claude/eager-brahmagupta-eafxl0`. Written 2026-12-14 (step 2, opus/high subagent).
Binding brief for step 3 (build), step 6 (calibration) and step 7 (third chain). Where it says MUST it is binding.
It extends `work/hardest-evals/design/BUILD-SPEC.md` (sections 2, 3, 5, 6, 10, 11 stay in force unless changed here).

Labels: **MEASURED** = from a file in this repository or from an offline computation that ran (source given);
**ESTIMATED** = a design guess, to be replaced by a measurement. No model name appears in any code identifier.

User request (verbatim, `work/eval-expansion/handoff/context/request.md`): "Give COUNT, LOGIC and SPEC the INDUCE treatment.
Use UNLOCK and GAME. Do the probe for suite v3. We should expand tasks and difficulty of tests greatly. We should have fair
suite exam separations for every model in order to have usable data for this goal. Let's make sure our tests also measure
accuracy and precision, not just speed."

## 1. What was measured (the facts this design rests on)

| # | Fact | Source |
|---|---|---|
| M1 | COUNT: every setting from Sonnet medium up stops at L5 (family 9: 4 letters, length 66, 7 blocks); every call they made at L6 (length 99) timed out. Haiku low and max L4. | MEASURED, RESULTS.md section 15, first chain table and Findings |
| M2 | LOGIC: Haiku low L6 (family 13 = 9 houses x 9 categories), Sonnet medium passed the top L8 (family 15 = 10 x 10); stronger settings only "assumed". | MEASURED, RESULTS.md 15; family sizes from `fam_logic.knobs` |
| M3 | SPEC: Haiku low passed the top L9 (family 13 = 1,342 rules); nobody else ran it. | MEASURED, RESULTS.md 15; `fam_spec.knobs(13)` |
| M4 | INDUCE second regime separates Haiku low (L4) from the rest, base settings above Haiku all L6, every Max setting L8 then timeout at L9. | MEASURED, RESULTS.md 15, second chain |
| M5 | UNLOCK horizons 3 3 4 3 5 5 3 5 (order: Haiku low, Haiku max, Sonnet medium, Opus high, Sonnet max, Fable high, Opus max, Fable max). The wall is L4 to L6, not L8: every failed call of the five settings above Sonnet medium was a timeout (L4 or L6). Fable high passed L5 in 1,022 s of the 1,200 s. | MEASURED, `chain4.py report --out work/hardest-evals/probes/chain2`; call files `probes/chain2/*/unlock/answers/*/calls/*.json` |
| M6 | GAME horizons 2 5 0 7 4 7 7 7. All four settings that reached L8 (Opus high and max, Fable high and max) timed out there; Opus high and Fable high passed L7 in 45 s and 56 s. | MEASURED, same report and call files |
| M7 | GAME ladder L7 rep 1 (family 13, seed 1) has take set {1, 2, 8}; its Grundy values are periodic with period 10 from n = 1. L8 rep 1 (take set {1, 3, 4}) has no period within its range. So the fast L7 passes probably used a shortcut that L6 and L8 do not offer. | MEASURED offline 2026-12-14 (this step), Grundy table of `fam_game._position(13..14, 1)` |
| M8 | Full prompt length (header included) and reference answer length, max over seeds 1-3, ladder L8: UNLOCK 2,471 and 23 characters; GAME 1,680 and 14. | MEASURED offline, `ladder.full_prompt`, `reference()` |
| M9 | UNLOCK search size T (`meta["T"]`, partial assignments the generator's search visits), seeds 1-3: L4 19,725-24,425; L5 34,060-42,520; L6 262,260-481,170; L8 1,246,012-1,712,286. | MEASURED offline, `ladder.instance("unlock", L, rep)["meta"]` |
| M10 | GAME table work W (definition in 6.2), seeds 1-3: L4 2,044-2,387; L5 2,687-4,886; L6 7,122-8,535; L7 13,326-17,670; L8 25,589-29,744. | MEASURED offline, `fam_game._table` on the generated instances |
| M11 | Timeouts: 33 of 214 calls (first chain), 19 of 117 (second chain). Share of failed calls that were timeouts, both chains: Haiku low 3/47, Haiku max 7/9, Sonnet medium 7/19, Opus high 7/10, Sonnet max 8/8, Fable high 6/8 (+1 spending cut-off), Opus max 8/8, Fable max 6/6. | MEASURED, `probes/chain*/*/*/runs.jsonl` |
| M12 | Mean cost of a finished call, both chains: Haiku low $0.027, Haiku max $0.105, Sonnet medium $0.457, Opus high $0.803, Sonnet max $0.738, Fable high $2.671, Opus max $0.334 (2 calls), Fable max $1.276. Cost per call roughly doubles per level near a setting's break. | MEASURED, `probes/chain*/*/*/answers/*/calls/*.json` |
| M13 | Per-call ceilings (90th-percentile tokens/s x 1,200 s x output price): Haiku $0.18, Sonnet $2.58, Opus $3.60, Fable $6.48. A timed-out call reports no cost and is charged at the ceiling. | ESTIMATED by rule, `chain4.py` CEILING (rates MEASURED on 64 calls) |
| M14 | The staged chain is not fair for this goal: start levels differ by setting, levels below the start are "assumed", tries per level are 1 to 3, the stop rule is 2 for Haiku low and 1 for the rest, and `evaluate.py` climbs each rep separately. | MEASURED, `chain4.py` STAGES, REPS, `decide()`; `evaluate.py do_ladder_run` |

Consequence: COUNT and UNLOCK/GAME at their tops measure mostly what finishes in 20 minutes (M1, M5, M6, M11). The new
work raises difficulty by STRUCTURE at bounded work, records speed beside the score, and runs every setting on the same
levels.

## 2. Common rules for all new work (binding)

- R1 All BUILD-SPEC section 2 module rules hold (Python 3.8, stdlib, `rng.R` only, deterministic, byte-identical on
  3.11-3.13, `generate` under 60 s for every offered level, under 1.5 GB). A level whose `generate` misses that on any of
  seeds 1-3 is not offered: the table ends below it and the docstring says so (as INDUCE did at family level 30).
- R2 Without cheating (BUILD-SPEC 11): one exact stated meaning per operation, the hypothesis class stated in full, the
  key certified, difficulty from SIZE and STRUCTURE only (never wording, hidden information, big numbers for their own
  sake, or a shorter time limit), the level table fixed by formula in this file before any model sees it, the ladder
  window placed from the Haiku 5.5 low calibration (step 6) and offline solver facts only, nothing tuned on a stronger
  model's answers.
- R3 Within one family (or one segment, section 6) the prompt wording is identical at every level apart from the
  instance data and the sentences that state which constraint classes are present.
- R4 Every family also exports the additions of section 8.3 (`score`, `work`); `check()` stays and MUST equal
  `score(...) == 1.0`.
- R5 New families are new modules (`fam_count2.py`, `fam_logic2.py`, `fam_spec2.py`); `fam_count.py`, `fam_logic.py`,
  `fam_spec.py` are not edited. UNLOCK and GAME get a new regime inside their modules at family levels that do not exist
  today (21+ and 31+); their existing levels stay byte-identical (manifest C0 proves it).
- R6 Names: `count2`, `logic2`, `spec2` (NAME and file suffix). Titles and SKILL strings name the task, never a model.

## 3. COUNT2: counting under symmetry and quotas (builder: sonnet/medium)

**INDUCE treatment.** COUNT (M1) grows only the string length, so its top measures how long exact addition takes.
COUNT2 keeps the task form (count words that avoid forbidden blocks, exact integers) and adds NEW operation classes
that change the model, not the length: circular reading (wrap-around), counting up to rotation (Burnside over the
divisors of n) and letter quotas (a counter dimension). Length n stays at most 30.

**Task (stated in the prompt, every definition once).** Words of length n over the first k letters of `ABCDE`. A set B of
forbidden blocks (length 2 to Lmax). Three counts are asked, always all three, always in this order:
1. LINE: words w1..wn in which no block occurs as consecutive letters (overlaps included).
2. RING: words w1..wn such that, reading around a circle (wn is followed by w1), no block occurs starting at any
   position, including blocks that cross from wn to w1. Words that are rotations of each other are counted separately.
3. NECKLACE: RING words counted up to rotation (a word and all its rotations count once).

Quota classes (stated only at levels that have them, and then they apply to all three counts):
- Q1 (from family level 4): letter A occurs exactly qA times.
- Q2 (from family level 9): also letter B occurs exactly qB times.
Every instance: n >= 2 x Lmax; block rules of COUNT (no block contains another; from level 3 at least one of length >= 3;
from level 4 one overlapping pair and one self-overlapping block); every count >= 2 and the three counts pairwise
different; NECKLACE >= 2.

**Answer.** `ANSWER: <line> | <ring> | <necklace>`. Each field a whole number; spaces, `,` `_` thousands separators and
wrapping backticks tolerated; exactly three fields separated by `|`, else unreadable. Prompt example:
`ANSWER: 123456 | 7890 | 321` with a sentence that it only shows the form.

**Level table (family levels; ESTIMATED until step 6).** `k` letters, `n` length, `b` blocks, `Lmax`, quotas.

| fam L | k | n | b | Lmax | quotas | divisors of n (Burnside terms) |
|---|---|---|---|---|---|---|
| 1 | 2 | 8 | 1 | 2 | - | 1 2 4 8 |
| 2 | 2 | 10 | 2 | 3 | - | 1 2 5 10 |
| 3 | 3 | 8 | 2 | 3 | - | 1 2 4 8 |
| 4 | 3 | 10 | 3 | 3 | A | 1 2 5 10 |
| 5 | 3 | 12 | 3 | 4 | A | 1 2 3 4 6 12 |
| 6 | 3 | 14 | 4 | 4 | A | 1 2 7 14 |
| 7 | 4 | 12 | 4 | 4 | A | 1 2 3 4 6 12 |
| 8 | 4 | 15 | 5 | 4 | A | 1 3 5 15 |
| 9 | 4 | 16 | 5 | 4 | A, B | 1 2 4 8 16 |
| 10 | 4 | 18 | 6 | 5 | A, B | 1 2 3 6 9 18 |
| 11 | 5 | 18 | 6 | 5 | A, B | 1 2 3 6 9 18 |
| 12 | 5 | 20 | 7 | 5 | A, B | 1 2 4 5 10 20 |
| > 12 | 5 | previous n + 2, rounded up to a number with >= 4 divisors | +1 up to 10 | 5 | A, B | |

Quota values: qA (and qB) drawn by the seed with n/(2k) <= q <= n/k; at least two divisors d of n with d x q / n whole
(so rotation terms with quota are not all zero). `meta`: knobs, the three counts, `work` (below), the Burnside terms.

**Key (generator).** Forbidden-pruned de Bruijn graph of order o = Lmax - 1 over k letters (nodes: words of length o;
edge u -> v when v = u[1:] + c and the window u + c contains no block at its end, and no block inside it). With a
weight x for letter A (and y for B), let M be the weighted adjacency matrix.
- LINE: number of walks of n - o edges from any start node whose own letters contain no block, coefficient of x^qA y^qB
  (plain DP over positions; for n <= o brute force).
- RING(d) for d >= 1: trace of M^d, coefficient of x^(qA d / n) y^(qB d / n) (0 when not whole). This counts words u of
  length d whose infinite repetition avoids every block; it is valid for every d, also d < o (closed walks in a de Bruijn
  graph are in one-to-one correspondence with periodic words). RING = RING(n).
- NECKLACE = (1/n) x sum over divisors d of n of phi(n/d) x RING(d); assert the sum divides exactly.
- `work(key)` = sum over the three counts of (nonzero edges of M) x (steps) x (quota states), as computed by the generator:
  a size measure recorded for calibration, not a bound.

**Two-way check (`selfcheck`).** (1) the transfer method above; (2) brute force over all k^n words with explicit
rotation orbits (canonical = least rotation) whenever k^n <= 2,000,000; (3) above that, a second DP written separately:
LINE by an Aho-Corasick automaton DP (as COUNT), RING by fixing the first Lmax - 1 letters and running the automaton
DP to the end with the wrap checked on the joined tail + head, NECKLACE by Burnside with RING(d) from method (3) for
every divisor d >= Lmax - 1 and by direct enumeration of the k^d periodic words for d < Lmax - 1.

**Wrong answers (`wrong`).** (a) RING given as LINE; (b) NECKLACE = RING // n (naive division); (c) quota ignored in
NECKLACE only (if that changes it); (d) RING with the wrap not checked for blocks longer than 2 (if different).
Each MUST score < 1.0.

**Grader.** Sub-answers Q = 3; sub i right iff the integer equals the key exactly. `score = right / 3`. Tolerance:
exact (integers). Each numeric sub-answer records `rel_err = |given - key| / max(1, |key|)`.

**Why a stronger model gets further.** The size grows the state space (k^(Lmax-1) de Bruijn nodes, x quota states)
and the number of Burnside terms, so it stresses working memory for a large exact table and bookkeeping across three
linked counts. The structure (wrap, rotation classes, periodic words with quotas) stresses insight: a weaker model
divides RING by n, forgets periodic fixed words, or checks the wrap for one block length only, and gets 1/3 or 2/3.

## 4. LOGIC2: grid logic with non-binary clues and forced search (builder: sonnet/medium)

**INDUCE treatment.** LOGIC (M2) is solved up to 10 x 10 by propagation over pairwise clues. LOGIC2 keeps the task
form (n houses in a row, m categories, distinct value words, unique arrangement, JSON answer) and replaces most clues by
NEW clue classes that are ternary, counting or logical, with a stated minimum amount of hypothetical reasoning.

**Clue classes (each defined once in exact words in the prompt; X, Y, Z, W values; k, d, s, c numbers).**

| class | text | meaning |
|---|---|---|
| P parity | `X is in an odd-numbered house` / `... even-numbered house` | house number of X is odd / even |
| A far | `X and Y are at least d houses apart` (d >= 2) | abs(h(X) - h(Y)) >= d |
| S sum | `the house numbers of X and Y add up to s` | h(X) + h(Y) = s (X and Y in different categories, so may share a house) |
| B between | `Y is somewhere between X and Z` | h(X) < h(Y) < h(Z) or h(Z) < h(Y) < h(X) |
| C count | `exactly c of X, Y, Z are to the left of W` | number of the three with house number < h(W) equals c |
| E either | `exactly one of these is true: <base clue>; <base clue>` | XOR of two base clues |
| I if | `if <base clue>, then <base clue>` | not first, or second |

Base clues = the nine LOGIC forms with their LOGIC meanings, printed in the same definition list. Values in one clue are
distinct words; any category mix is allowed.

**Search classes (generator's own propagator).** g0: generalized arc consistency of every clue over the house sets plus
naked/hidden singles per category, to a fixed point, solves the puzzle. g1: not g0, but repeated failed-literal probing
(assume "value v in house h", run g0 propagation; a contradiction removes that pair) to a fixed point solves it. g2: not
g1 (needs a nested assumption). `meta["search_class"]` records the class; the level demands at least the table's g.

**Level table (family levels; ESTIMATED until step 6).** sigma = minimum share of clues from the new classes.

| fam L | n | m | sigma | new classes allowed | min search class | max `X is in house k` |
|---|---|---|---|---|---|---|
| 1 | 5 | 4 | 0.3 | P A S | g0 | 1 |
| 2 | 5 | 5 | 0.4 | P A S B | g0 | 1 |
| 3 | 6 | 5 | 0.4 | all but E I | g1 | 0 |
| 4 | 6 | 6 | 0.5 | all | g1 | 0 |
| 5 | 7 | 6 | 0.5 | all | g1 | 0 |
| 6 | 7 | 7 | 0.6 | all | g1 | 0 |
| 7 | 8 | 7 | 0.6 | all | g2 | 0 |
| 8 | 8 | 8 | 0.6 | all | g2 | 0 |
| 9 | 9 | 8 | 0.7 | all | g2 | 0 |
| 10 | 9 | 9 | 0.7 | all | g2 | 0 |
| 11 | 10 | 9 | 0.8 | all | g2 | 0 |
| 12 | 10 | 10 | 0.8 | all | g2 | 0 |
| > 12 | +1 to n and m in turn (n first) | | 0.8 | all | g2 | 0 |

**Build.** Random solution; draw true clues (new classes with weight so that the share reaches sigma after
minimisation; redraw clues that are implied by g0 propagation of the clues already chosen); add until exactly one
solution (bitmask domains, propagation, DFS, count up to 2); remove every clue whose removal keeps exactly one
solution (one pass in seeded random order: minimal); check sigma and the search class; else retry with the next
sub-seed (at most 40 tries, then the level is not offered, R1). Bitmask GAC with per-clue support tables is required to
meet R1 at 10 x 10.

**Answer.** As LOGIC: `ANSWER: [["..", ...], ...]`, n houses from house 1, each with its m values in the category order
of the prompt; the parser of LOGIC (case, spaces, quotes tolerated). Unreadable or wrong shape: score 0.

**Wrong answers.** Two values of one category swapped between two houses (score (m-1)/m); two whole houses swapped
(score 0); the unique solution under one misread class, where it differs (B read inclusive; C counting the same house
as left; A read as "exactly d"; I read as "if and only if").

**Grader.** Sub-answers Q = m: category c is right iff every house holds its correct value of c. `score = right / m`.
Also recorded (diagnostic, not the score): `cells_right / (n x m)`. Discrete, exact.

**Why a stronger model gets further.** Ternary and counting clues cannot be used by pairwise elimination, so the model
must hold several candidate placements at once; g1/g2 force case analysis with refutation (nested at g2) over a grid
that grows to 10 x 10. Stressed: working memory and systematic search, not reading.

## 5. SPEC2: specification with control flow and hidden state (builder: sonnet/medium)

**INDUCE treatment.** SPEC (M3) grows the number of straight-line rules; Haiku low writes 1,342 of them correctly. SPEC2
keeps the task form (write `transform(rec)` for numbered rules, no way to run it, graded on hidden records) and the
same record (`qty`, `price`, `score` int; `name`, `code` str; `tags` list of str; `vip` bool; `region` str) and the SPEC
preamble meanings, and adds NEW rule classes whose effect depends on control flow and state:

| class | text form (exact, defined in the preamble) | meaning |
|---|---|---|
| T tag loop | `For each tag, in order: if <tag condition>, <tag action>.` | builds a new list from the old one; tag conditions: starts with, ends with, length at least/at most, contains letter, is one of; tag actions: uppercase it, replace it by w, remove it, append s to it, keep it once (first occurrence) |
| O original | `the original <field>` inside any condition | the value the field had when `transform` was called |
| G first-match group | `Rules a to b form a group: only the first rule of the group whose condition is true is applied.` | the other rules of the group are skipped; a rule without condition is always true |
| R repeat | `Repeat rules a to b, in order, while <condition>, at most r rounds.` | condition checked before each round; after r rounds stop even if true |
| K counter | `add j to the counter`, `the counter is at least c`, `set qty to the counter` | an integer that starts at 0, not part of the record |
| X expression | `set <int field> to <field> * a + <field> // b - c`, `set code to the first c letters of name followed by the last digit of qty` | integer arithmetic with the SPEC meanings of `//` and `%` |

Base SPEC rules (conditions and actions of SPEC) fill the rest. Structures nest (a group inside a repeat, a repeat
inside a group member is NOT allowed: a group member is one rule).

**Level table (family levels; ESTIMATED until step 6).** K rules; counts of each structure; nesting depth = groups
inside repeats.

| fam L | K | tag loops | original refs | groups (size) | repeats (r <= ) | counter rules | X rules | nesting |
|---|---|---|---|---|---|---|---|---|
| 1 | 6 | 1 | 0 | 0 | 0 | 0 | 1 | 1 |
| 2 | 9 | 1 | 1 | 0 | 0 | 0 | 1 | 1 |
| 3 | 13 | 2 | 1 | 1 (3) | 0 | 0 | 2 | 1 |
| 4 | 18 | 2 | 2 | 1 (3) | 0 | 2 | 2 | 1 |
| 5 | 25 | 3 | 2 | 1 (4) | 1 (3) | 3 | 3 | 1 |
| 6 | 34 | 4 | 3 | 2 (4) | 1 (3) | 4 | 3 | 1 |
| 7 | 46 | 5 | 4 | 2 (4) | 2 (4) | 5 | 4 | 2 |
| 8 | 62 | 7 | 5 | 3 (5) | 2 (4) | 6 | 5 | 2 |
| 9 | 84 | 9 | 6 | 4 (5) | 3 (5) | 8 | 6 | 2 |
| 10 | 113 | 12 | 8 | 5 (5) | 3 (5) | 10 | 8 | 2 |
| 11 | 152 | 16 | 10 | 6 (6) | 4 (6) | 12 | 10 | 3 |
| 12 | 205 | 20 | 12 | 8 (6) | 5 (6) | 15 | 12 | 3 |
| > 12 | x1.35 (rounded) | x1.35 | x1.35 | x1.35 | +1 | x1.35 | x1.35 | 3 |

**Hidden tests and coverage (MUST, asserted while generating, as SPEC).** 300 records (max(300, K) above level 12),
witnesses from a seeded pool. Everything SPEC asserts, plus: every group member is the first true member on some test
and is skipped (an earlier member true) on another; every repeat runs 0, 1 and at least 2 rounds on some tests and
stops at the cap r with the condition still true on some test; every tag-loop condition is true for some tag and false
for another on some test, and its action changes some output; every counter threshold moved by one changes some output;
every `original` reference differs from the current value on some test where that changes the output. A structure that
cannot be covered is regenerated.

**Answer.** ANSWER_KIND `"code"`: the last python block defining `transform`. Run as SPEC: child process `python3 -I`,
20 s for all tests, outputs compared exactly including types.

**Wrong answers.** A group read as "apply every true member"; a repeat that checks its condition after the round
(do-while); a tag loop that removes while iterating the same list (skips the next tag); `original` read as current;
one threshold off by one. Each where it changes some test.

**Grader.** Sub-answers Q = number of hidden tests; a test is right iff the returned dict equals the expected exactly.
`score = right / Q`. Code that does not load, has no `transform`, or exceeds the 20 s: score 0, `wrong_kind` `code-error`
or `code-timeout`. Also recorded: per-field share right (diagnostic). Exact (no tolerance).

**Why a stronger model gets further.** K grows, but the stress is state that is not written down: which group member
fired, how many rounds ran, the counter, the original values, a list rebuilt while read. A model that translates rules
one at a time without tracking control flow makes errors that the coverage guarantees will expose.

## 6. UNLOCK and GAME: kept, plus the X segment (harder, not longer) (builder: sonnet/medium)

### 6.1 What stays, what is added

- Ladder L1-L8 of both families stay as they are (instances byte-identical, manifest items unchanged).
- New: an X SEGMENT at ladder L9-L12 for each family. Its instances come from a new regime of the same module
  (UNLOCK family levels 21-24, GAME family levels 31-34; 25+ and 35+ by formula). The old extension levels (UNLOCK L9 =
  family 10, GAME L9-L12 = family 15-18) are no longer used; no record uses them (MEASURED: the chain2 report has no
  UNLOCK or GAME level above 8).
- The X segment is entered by EVERY setting, whatever it did at L1-L8 (section 7: the stop rule restarts at L9). Reason:
  at L8 every setting that got there timed out on GAME (M6) and UNLOCK's wall is L4-L6 (M5), so "climb past L8" would
  measure nothing; the X levels are harder by structure at a work size that settings finished.
- Length bound (MUST, tested by check4 C10, section 10). For every X level and seeds 1-3:

| family | full prompt chars <= | reference answer chars <= | work(key) in | anchor |
|---|---|---|---|---|
| UNLOCK | 2,471 | 23 | [19,725, 42,520] (T) | prompt and answer: ladder L8 maxima (M8); work: ladder L4-L5 band (M9), the last levels any setting above Haiku passed |
| GAME | 1,680 | 14 | [2,044, 8,535] (W) | prompt and answer: ladder L8 maxima (M8); work: ladder L4-L6 band (M10), L6 being the last aperiodic level passed (M6, M7) |

  All three numbers are at or below the L8 values, as required. Expected output and reasoning length are bounded through
  `work(key)`: the size of the search (UNLOCK) or of the value table (GAME) a correct solution must cover.

### 6.2 GAME X (family levels 31+)

`work(key)` (GAME) = sum for n = 0 .. (largest heap) of the number of legal moves on one heap of n stones (takes in the
take set with t <= n, plus unequal splits when splitting is allowed). The value table a correct solution builds.

Fixed for all X levels: same rules text as GAME L5+ (takes from a 3-element set drawn from 1..9, unequal splits allowed);
heaps 5 to 8; heap sizes in [ceil(N/2), N] with N chosen so that work(key) lies in the band; exactly ONE winning move;
full prompt <= 1,680 chars (a position that exceeds it is redrawn). The answer form and prompt text are GAME's.

Structure steps (each level keeps every earlier step):

| X | ladder | family | added structure |
|---|---|---|---|
| X1 | L9 | 31 | APERIODIC: no (preperiod p0, period p) with p0 + 2p <= N + 1 fits g(0..N) (exact test). Removes the shortcut of M7. |
| X2 | L10 | 32 | DECOYS >= 2: legal moves that do not win but leave value 0 under a misreading: m1 values computed with takes only (no splits); m2 splits into equal parts allowed; m3 "take ANY number up to the largest in the set". The generator counts decoys under m1-m3 on the real position. |
| X3 | L11 | 33 | DECOYS >= 3, the take set does not contain 1 (heaps with no move stay; the prompt's existing sentence), the winning move is a split |
| X4 | L12 | 34 | DECOYS >= 4, every heap has value >= 2 and no two heaps have equal value (no pair cancels), so the xor needs every heap |
| > X4 | L13+ | 35+ | DECOYS + 1 per level up to 8, while the band holds; else the table ends (R1) |

Key and checks: the three GAME ways (Grundy DP, separately written recursive Grundy, plain win/lose search on the real
position when feasible, else on three scaled siblings with the same rules) MUST agree on the set of winning moves; the
aperiodicity, decoy count and band are re-checked in `selfcheck`. Wrong answers: one decoy of each misreading present,
a legal losing move in another heap, an illegal take. Grader: Q = 1, score 1 or 0; `wrong_kind` in `decoy-m1`,
`decoy-m2`, `decoy-m3`, `legal-losing`, `illegal`, `unreadable` (computed from the key, never shown).

Why stronger gets further: the table must actually be built (no period to spot), and plausible misreadings give
answers that look right; the stress is exactness and rule fidelity at a size that strong settings finished (M6).

### 6.3 UNLOCK X (family levels 21+)

`work(key)` (UNLOCK) = `meta["T"]` as today (partial assignments visited by the exact depth-first count).

Fixed for all X levels: inputs v in 4..6, gates k <= 9, (v, R, k) chosen deterministically from the candidates
(4,14,7) (4,19,8) (5,11,8) (5,14,9) (4,24,8) (6,9,9) so that T lies in the band; EXACTLY ONE in-range input returns True;
full prompt <= 2,471 and answer <= 23 chars. Same prompt text as UNLOCK except one changed number sentence: "Exactly
one input in this range makes it return True" (R3: the sentence is the same at every X level).

| X | ladder | family | added structure |
|---|---|---|---|
| X1 | L9 | 21 | at least ceil(k/2) final blocks (pure checks of the mixed state; base: ceil(k/3)) |
| X2 | L10 | 22 | NEAR-UNLOCKS >= 3: inputs that pass every gate except the last (counted exactly by the search) |
| X3 | L11 | 23 | flat front: every front gate passes at least 1/3 of what reaches it (no early strict gate), near-unlocks >= 6 |
| X4 | L12 | 24 | every gate condition reads both s and t, every state update mixes at least 3 inputs or both states, near-unlocks >= 10 |
| > X4 | L13+ | 25+ | near-unlocks x1.5 per level while the band holds; else the table ends (R1) |

Two-way checks: UNLOCK's (closure interpreter vs exec of the rendered text vs the checked interpreter; brute force through
the exec'd text when D <= 200,000), plus the exact count of passing inputs (= 1) and of near-unlocks. Wrong answers: two
near-unlocks; the passing input with one value moved by 1 (must fail); an out-of-range input. Grader: Q = 1, score 1
or 0; `wrong_kind` in `near-unlock` (passes all but the last gate), `early-fail` (with `gates_passed` / k recorded),
`out-of-range`, `unreadable`.

Why stronger gets further: no larger search space than L4-L5, but the deciding information sits in the last gates and
decoys pass almost everything; it rewards reasoning backward through the state and penalises forward guessing.

## 7. Fairness rule (binding for step 7)

| item | rule |
|---|---|
| settings | the eight of section 10 of BUILD-SPEC: Haiku 5.5 low and max, Sonnet 5.5 medium and max, Opus 5.5 high and max, Fable 5.2 high and max |
| instances | identical for every setting: ladder level L, try t uses rep t (seeds 1, 2, 3) of the current EPOCH |
| levels | every setting starts every segment at its first level: L1 (COUNT2, LOGIC2, SPEC2, UNLOCK and GAME base), L9 (UNLOCK and GAME X). Nothing is "assumed" passed or failed. The levels offered above 8 are fixed for all before step 7 (`chain4.py preverify`, section 10); a level that does not verify is dropped for everyone. |
| tries | 3 per level, all three always run (parallel), for every setting |
| time | 1,200 s per call for every setting (as both earlier chains) |
| per-call cap | the same rule for all: spending limit = 1.5 x ceiling(model, 1,200 s) + prompt allowance (`chain4.py`); by construction it binds only after the time limit would, so the time limit is the cap in force; no output-token override is set for any setting |
| level passed | at least 2 of the 3 tries with score 1.0 |
| horizon | per segment: the last level L such that every level from the segment's first level to L passed (0 / "X0" if the first failed). UNLOCK and GAME report two horizons: base (L1-L8) and X (L9-L12) |
| timeout | a failed try: score 0, outcome `timeout` |
| refused by the model | a failed try: score 0, outcome `refused`, `refused_by: model` |
| refused by the service (usage or model limit, e.g. MEASURED "You've hit your Fable limit", or overload after one retry) | NOT a try: outcome `refused`, `refused_by: service`, no score; the call is made again later (after the reset). A level with such a call is `incomplete`; a horizon resting on an incomplete level is printed as `>= L` |
| infrastructure error | retried once at once, then the run is an error and resumes on rerun (as today) |
| stop | per (setting, family, segment): after the first failed level, the levels above it in that segment are not run (`skipped: stop`). Same rule for every setting (old rule: 2 for Haiku low, 1 for the rest). The X segment of UNLOCK and GAME starts anyway. |
| budget stop | before a (setting, family, segment) is started, the chain needs room for 3 x ceiling x (levels left, at most 2); if the chain budget or the stage cap lacks it, the whole (setting, family, segment) is `deferred: budget` and never half-run |
| order | stages cheapest first as `chain4.py` STAGES; inside a stage, families in parallel; inside a family, level by level (all 3 tries of L finish before L+1 starts) |
| reuse | a call already on disk with the same model, effort, task id, family level, rep, timeout and prompt sha256 is reused (e.g. chain2 calls on UNLOCK and GAME L1-L8, reps 1-2), and marked `reused` |

## 8. Scoring: accuracy and precision apart from speed

### 8.1 Score and outcome kinds (one per call)

`score` in [0, 1] = fraction of the call's sub-answers that are right (rounded to 4 decimals; partials are exact
fractions right/Q). Q per family: COUNT2 3, LOGIC2 m, SPEC2 number of hidden tests, UNLOCK 1, GAME 1. Every tolerance is
EXACT: no family here has a real-valued answer (integers, discrete placements, exact program outputs). The `tol` field
exists so that a later family can set one.

Outcome kinds (first that applies wins):

| kind | when | score |
|---|---|---|
| `refused` | service refusal (not a try) or model refusal (stop reason reported as a refusal by the CLI) | none (service) / 0 (model) |
| `timeout` | the 1,200 s limit ended the call | 0 |
| `output-limit` | the call ended at the spending limit (CLI subtype contains "budget") or at the output token limit (stop reason max tokens) | graded on the text received (usually 0) |
| `correct` | graded, score = 1.0 | 1 |
| `partial` | graded, 0 < score < 1. Only possible when Q >= 2 (COUNT2, LOGIC2, SPEC2); never for UNLOCK or GAME | as graded |
| `wrong` | graded, score = 0, with `wrong_kind` (`unreadable` when no ANSWER line / code block or the parser rejects it; family kinds of sections 3-6) | 0 |

"Partial" means exactly: the call returned within the limits, its final answer was readable, at least one sub-answer was
right and at least one was wrong.

### 8.2 Record fields (chain4.py and evaluate.py write these; schema tag `t4rec/2`)

Per call, `calls/<id>.json` (fields added to the existing ones; existing fields keep their meaning):

| field | type | meaning |
|---|---|---|
| `schema` | str | `t4rec/2` |
| `family`, `level`, `fam_level`, `rep` | str, int, int, str | task; `rep` is the try (1-3) |
| `segment` | str | `base` or `x` |
| `model`, `effort` | str | setting asked for (`actual_model`, `model_mismatch` as today) |
| `outcome` | str | one kind of 8.1 |
| `refused_by` | str or null | `service` / `model` |
| `score` | float or null | null only for a service refusal |
| `sub_total`, `sub_right` | int | Q and right sub-answers |
| `sub` | list of 0/1 | per sub-answer (COUNT2, LOGIC2; SPEC2 stores only `sub_right` and `field_share`) |
| `wrong_kind` | str or null | family kind (never an expected value) |
| `num` | list | per numeric sub-answer: `{"i", "rel_err", "within_tol", "close"}`; `close` = rel_err <= 1e-3 |
| `diag` | dict | family diagnostics (`cells_right`, `field_share`, `gates_passed`, `decoy`) |
| `wall_s`, `api_s` | float | seconds (wall clock, API) |
| `output_tokens`, `thinking_tokens`, `input_tokens` | int | usage (thinking = `thinking` today) |
| `cost_usd`, `cost_estimated` | float, bool | MEASURED cost, or the ceiling with `cost_estimated: true` for a timed-out call |
| `reused` | bool | taken from an earlier chain |

Per run record in `runs.jsonl` (added; `tasks` stays 1.0/0.0 = score 1.0 so `ladder.horizon_rows` works unchanged):
`protocol` (`fair`), `task_score` {id: score}, `task_outcome` {id: kind}, `task_sub` {id: [right, total]}.

### 8.3 Interface additions (no existing signature changes)

- Family module, optional: `score(key, answer) -> (float, dict)` (dict: `sub`, `wrong_kind`, `num`, `diag`; never the
  expected value); `work(key) -> int`. Families without `score` get 1.0/0.0 from `check`.
- `ladder.py`: `score_reply(fam, level, rep, reply) -> dict` (never raises); `grade-one ... --json` prints that dict;
  plain `grade-one` output unchanged. `parse_id` accepts digits after the first letter: `^([a-z][a-z0-9]*)-L(\d+)$`.
  `FAMILIES` gains `count2`, `logic2`, `spec2` at the end. `OFFSET` gains their offsets (step 6). New `XBASE = {"unlock":
  21, "game": 31}`: for these families `fam_level(f, L) = XBASE[f] + L - 9` when L >= 9, else as today.
- `grade4.py`: unchanged (pass/fail contract). Scores come from `grade-one --json`.
- `evaluate.py` (ladder mode): call `grade-one --json`, classify the outcome, write the fields above. Detect a service
  refusal from the CLI result text or error (constant `SERVICE_REFUSAL_PATTERNS`, starting with the MEASURED Fable-limit
  message) and record it without counting a try.
- `chain4.py`: `--protocol fair` (default stays `staged`, so `probes/chain` and `probes/chain2` report as before). Fair
  mode runs one evaluate.py call per level: folder `OUT/<stage>/<family>/L<k>/`, `--reps 3 --parallel 3 --levels k-k
  --ladder-stop 0`, then decides pass/fail and the next level itself (level-synchronous; evaluate.py climbs each rep on
  its own, M14). New `preverify` command; `report` prints the tables of 8.4; `spent` unchanged in meaning.

### 8.4 How it is reported (chain4.py report, fair protocol; step 9 writes RESULTS from it)

Per family, segment and setting:

| measure | definition |
|---|---|
| passes per level | k/3 per level run |
| horizon | section 7 |
| accuracy (all) | mean score over every try of every level run (timeouts and model refusals 0) |
| accuracy (answered) | mean score over tries with outcome `correct`, `partial` or `wrong`: accuracy with speed taken out |
| accuracy (common levels) | mean score over the levels that all eight settings ran in that segment (paired across settings) |
| precision: spread | per level, max - min of the three scores; reported as the mean over levels run, and the share of levels with spread 0 |
| precision: agreement | per level, share of sub-answers given identically by all three tries (right or wrong) |
| precision: tolerance misses | numeric sub-answers not within tolerance, and among them the `close` ones (rel_err <= 1e-3, arithmetic slip) |
| outcome counts | correct / partial / wrong (by `wrong_kind`) / timeout / output-limit / refused, each apart |
| speed (beside, never mixed) | median `wall_s` and median `thinking_tokens` per level, for correct and for not-correct tries apart; tokens per correct try; cost per correct try |

No figure combines score with seconds or tokens. Every cell carries n (tries). Levels not run are blank, never 0.

## 9. Difficulty target and calibration (steps 6 and after 7)

**Target (per family, per segment).** Among the eight settings, the horizons take at least 3 distinct values
(e.g. not "everyone from Sonnet medium up at L5", M1). For UNLOCK and GAME the target is met if the base or the X
segment meets it. A target is checked on complete settings only (no `deferred`, no `incomplete`).

**Step 6 (Haiku 5.5 low only, MEASURED cost of the earlier three calibrations $0.70).** For COUNT2, LOGIC2, SPEC2:
2 tries per family level from family level 1 up, stop after 2 failed levels in a row (level passed = at least 1 of 2, as
`probes/cal-*`). Let h = the last family level of the first unbroken run of passed levels. Set `OFFSET = max(0, h - 3)`:
ladder L3 is Haiku low's last pass, L4 its expected break, and L5-L12 (8 levels) stay above it. Reason, MEASURED (M4-M6):
the best setting got at most 5 levels above Haiku low's horizon in the second chain, so 8 levels of headroom is enough.
If Haiku low passes every level that generates (as SPEC and first-regime INDUCE did), extend the table by its formula
and calibrate again; if it is still topped at the generation limit, record "does not separate Haiku low" and leave the
family out of step 7. For the X segments: 2 tries per X level, no offset (X1 stays L9); record Haiku low's X horizon.
If Haiku low passes X1-X4 every time, the X segment gets its next structure steps (X5+) before step 7, never more length.

**After step 7, if a family or segment misses the target (pre-registered here, decided from counts only: horizons and
outcome kinds, never from reading answers).** No rewording. Resize only, under a new version name (`count2b`, `game-xb`,
new manifest items, old records kept), then step 6 and step 7 for that family alone:

| case | test | resize |
|---|---|---|
| topped | >= 2 settings pass the top level | extend the table by its formula (+4 levels) |
| clustered | >= 6 settings share one horizon h below the top | halve the size step per level from family level (h + OFFSET - 1) up (finer levels) |
| time wall | >= half of the failed tries at the settings' break levels are timeouts | cap `work` at the band of the highest level passed by >= 4 settings and add the next structure step instead of size (the X method) |
| floor | Haiku low fails ladder L1 | lower the offset from a new Haiku low calibration |

## 10. Independent solvers and check4.py (step 3)

**Solver rule (BUILD-SPEC 5, unchanged).** Each solver is written ONLY from prompts printed by `ladder.py show` (a prompt
folder the builder exports: levels 1-12, seeds 1-3) and from sections 3-6 of this file, by a different subagent than
the family's builder, which MUST NOT open any `fam_*.py`. A prompt that is ambiguous or wrong is reported with its
exact sentence: a finding, fixed in the wording before any scored run (as RISES in INDUCE), never worked around.

| file | method (its own, from the text) | must pass |
|---|---|---|
| `verify/verify_count2.py` | parse k, n, blocks, quotas; brute force with explicit rotation orbits when k^n <= 2,000,000; else its own transfer matrix over (last Lmax-1 letters) and Burnside with periodic words; exposes `solve`, `counts` | levels 1-12, seeds 1-3, every sub-answer equal to the key |
| `verify/verify_logic2.py` | parse values and clues into its own meaning table (one function per clue text form); brute force over permutations when (n!)^m <= 2,000,000, else its own CSP with cell branching; `count_solutions(prompt, 2) == 1`; its own g0/g1 test where it runs in 60 s | levels 1-12, seeds 1-3; uniqueness on every level; search class agrees on levels 1-6 |
| `verify/verify_spec2.py` | an interpreter of the English rules (own parser of each rule form, own control-flow engine); `solve` returns source that embeds the parsed rules and the interpreter | levels 1-12, seeds 1-3: score 1.0 on the hidden tests |
| `verify/verify_unlock.py` (extended, new functions) | its exhaustive prefix-pruned search from the text (as today) on X levels; `passing_inputs` must find exactly one; new `near_unlocks(prompt)` counts inputs failing only the last gate by instrumenting the gate lines of the text | ladder L1-L12, seeds 1-3 |
| `verify/verify_game.py` (extended) | its Grundy method plus plain search where it finishes; new `period_free(prompt)` (its own period test) and `decoys(prompt)` (its own m1-m3 tables) | ladder L1-L12, seeds 1-3; unique winning move on X levels |

**check4.py additions** (all offline, 0 failed before step 6):

| check | content |
|---|---|
| C0-C9 | as today, over 13 families (C1/C2 also via `grade-one --json`) |
| C5 | extended to `count2`, `logic2`, `spec2` (levels 1-8, seeds 1-3) |
| C10 length | UNLOCK and GAME ladder L9-L12, seeds 1-3: full prompt chars, reference answer chars and `work(key)` within the 6.1 table; prints the numbers |
| C11 score | every family, levels 1-8 (and 9-12 with `--slow`), seeds 1-3: `score(reference) == 1.0`; each `wrong()` answer < 1.0; a perturbed reference < 1.0 (COUNT2: +1 on one field, score exactly 2/3; LOGIC2: two values of one category swapped, exactly (m-1)/m; SPEC2: the reference with one rule dropped; UNLOCK: one input +1 mod (R+1); GAME: another legal move); every score in [0, 1] and a multiple of 1/Q; `check()` ok iff score == 1.0 |
| C12 determinism | `grade-one --json` twice byte-identical; `score` never prints or returns an expected value (scan of the dict for the key's values) |
| C13 solvers high | (`--slow`) every solver on ladder L9-L12, seeds 1-3, 60 s each |
| C8 | `--dry-run` count of the fair protocol = segments x levels x 3 tries x settings (upper bound) |
| C9 | `chain4.py selftest` covers the fair protocol: level-synchronous climb, stop after the first failed level, X segment entered after a failed L8, service refusal not counted and retried, timeout counted, budget deferral whole, reuse by sha |

`chain4.py preverify --out DIR` (step 3 builds, step 6 runs): runs the family selfcheck and the solver on every level
above 8 for seeds 1-3 and writes `verified.json`; step 7 starts only when it is complete.

## 11. Build split for step 3

| order | who | work | files |
|---|---|---|---|
| 1 | harness subagent, opus/high | interface additions 8.3 (regex, FAMILIES, OFFSET placeholders 0, XBASE, `score_reply`, `grade-one --json`); evaluate.py record fields and outcome classification; selftest_eval.py cases | `tests/tier4-ladder/ladder.py`, `skill/token-budget-runner/scripts/evaluate.py`, `skill/token-budget-runner/scripts/selftest_eval.py` |
| 2 (parallel) | builder A, sonnet/medium | COUNT2 per section 3, with `score`, `work`, selfcheck; exports prompts (`ladder.py show`) to `work/eval-expansion/prompts/count2/` | `tests/tier4-ladder/fam_count2.py` |
| 2 | builder B, sonnet/medium | LOGIC2 per section 4 | `tests/tier4-ladder/fam_logic2.py` |
| 2 | builder C, sonnet/medium | SPEC2 per section 5 | `tests/tier4-ladder/fam_spec2.py` |
| 2 | builder D, sonnet/medium | UNLOCK X regime (family 21+) and GAME X regime (family 31+) per section 6, plus `score` and `work` for both; family levels below 21 / 31 byte-identical | `tests/tier4-ladder/fam_unlock.py`, `tests/tier4-ladder/fam_game.py` |
| 3 (after each builder) | solver subagents, opus/high, one per family, none of them a builder, never opening `fam_*.py` | section 10 solvers from the exported prompts | `tests/tier4-ladder/verify/verify_count2.py`, `verify_logic2.py`, `verify_spec2.py`, `verify_unlock.py`, `verify_game.py` |
| 3 | grader reviewer, opus/high (may open `fam_*.py`; not a solver) | review each `score()` against 8.1 and the family section; write C10-C13 | `tests/tier4-ladder/check4.py` |
| 4 | harness subagent, opus/high | `chain4.py --protocol fair`, `preverify`, report tables 8.4, selftest | `tests/tier4-ladder/chain4.py` |
| 5 | orchestrator | `ladder.py manifest --write` (old items MUST be unchanged: diff of manifest.json shows additions only), `check4.py` 0 failed, `selftest_eval.py` and `selftest.py` 0 failed | `tests/tier4-ladder/manifest.json` |

Interfaces of `ladder.py` and `grade4.py` stay as they are; everything in 8.3 is an addition. A builder never runs
`claude` (BUILD-SPEC 1). Builders cap memory (`ulimit -v 4000000`) and commit work in progress through the orchestrator.

## 12. Budget sanity for step 7

Segments: COUNT2, LOGIC2, SPEC2 (L1-L12 each), UNLOCK base, GAME base (L1-L8), UNLOCK X, GAME X (L9-L12): 7 segments,
68 levels in all.

**Calls.** Upper bound (no stop): 68 levels x 3 tries x 8 settings = 1,632 calls. With the stop rule, levels run =
horizon + 1 (capped at the segment top). ESTIMATED from the target spread (new families: Haiku low h = 3, then 4, 5,
6, 6, 7, 7, 8 for the other seven settings), MEASURED chain2 horizons for UNLOCK and GAME base (M5, M6), and an X horizon
of 1 to 3:

| segment | levels run (8 settings) | calls |
|---|---|---|
| COUNT2, LOGIC2, SPEC2 | 54 each (ESTIMATED) | 3 x 162 = 486 |
| UNLOCK base | 4+4+5+4+6+6+4+6 = 39 | 117 |
| GAME base | 3+6+1+8+5+8+8+8 = 47 | 141 |
| UNLOCK X, GAME X | 25 each (ESTIMATED) | 2 x 75 = 150 |
| total | | about 894 calls (ESTIMATED), less the reused chain2 calls (at most 56: the MEASURED count of chain2 call files on these two families, reps 1-2) |

**Cost per (setting, segment)** ESTIMATED as 3 x (2 x c + f): the passed levels cost about twice the last passed level
(c, from M12: cost about doubles per level), plus one failed level at f = p x ceiling + (1 - p) x c, p = MEASURED
timeout share of failed calls (M11), ceiling M13.

| setting | c (ESTIMATED from M12) | f | per segment | 7 segments | cumulative, stage order |
|---|---|---|---|---|---|
| Haiku 5.5 low | $0.05 | $0.06 | $0.47 | $3.3 | $3.3 |
| Haiku 5.5 max | $0.12 | $0.17 | $1.22 | $8.5 | $11.8 |
| Sonnet 5.5 medium | $0.80 | $1.46 | $9.18 | $64.3 | $76.1 |
| Opus 5.5 high | $1.20 | $2.88 | $15.84 | $110.9 | $187.0 |
| Sonnet 5.5 max | $1.00 | $2.58 | $13.74 | $96.2 | $283.2 |
| Fable 5.2 high | $3.50 | $5.74 | $38.22 | $267.5 | $550.7 |
| Opus 5.5 max | $1.20 | $3.60 | $18.00 | $126.0 | $676.7 |
| Fable 5.2 max | $2.50 | $6.48 | $34.44 | $241.1 | $917.8 |

About $918 ESTIMATED for the full fair rule (timed-out calls at the ceiling, an upper estimate; the X segments are built
to time out less). Cross-check: chain2 cost $111 for 117 calls, about $0.95 a call (MEASURED $35.28 + ESTIMATED $76.14,
RESULTS 15); 894 calls x $0.95 = $849.

**Against the $200 step cap: it does not fit.** In stage order, $200 covers the first four settings on all seven
segments (Haiku low, Haiku max, Sonnet medium, Opus high: $187 ESTIMATED). The budget stop of section 7 then defers
Sonnet max, Fable high, Opus max and Fable max whole (no half-run family). The orchestrator must either take that
(four settings measured fairly, four deferred and labelled so) or ask the user for about $730 more (ESTIMATED, likely
$450-730 since the ceiling charge is an upper bound). Fable stages also need step 4's plan reading to show the Fable
limit clear; otherwise their calls are `refused (service)` and wait for the reset.

**What a setting skips when it stops.** Inside a segment: every level above its first failed level (`skipped: stop`).
UNLOCK and GAME: a stop in L1-L8 never skips L9-L12. A budget deferral skips the whole (setting, family, segment).
Skipped levels are blank in every table and never enter an accuracy mean.

## 13. Relation to step 5 (suite v3 probe)

Step 5 (`calibration/HANDOFF.md`) probes the bench suite v3 tasks (`definition-audit`, `bugfix-library` and the three
no-tools tasks) with Haiku low and Sonnet medium, 3 repeats, through `evaluator.py bench`. It is a separate suite and
does not set any tier4 level. It shares the scoring vocabulary: v3 rows already store `checks`, `score` (share of checks
passed) and `grade_note` (EVALUATOR.md, suite v3), the same meaning as `score` here (fraction of sub-answers right).
Step 9 reports both with the outcome kinds of 8.1 (a v3 run that times out is `timeout`, kept apart from its partial
score, which `bugfix-library` still grades). Step 5 needs nothing from step 3 and can run before or beside it, after
step 4's plan reading.

## 14. Open problems found while writing this

1. Budget: the fair rule costs about $918 ESTIMATED for eight settings; the $200 step-7 cap covers four (section 12).
2. The request's premise "every setting timed out at L8" holds for GAME (all four settings that reached L8, M6) but
   not for UNLOCK, whose wall is L4-L6 (M5); the UNLOCK X work band is therefore anchored at L4-L5, below the L8 budget.
3. GAME L7 rep 1 is periodic (M7): its fast passes probably used a shortcut, so the chain2 GAME horizons of L7 partly
   measure that instance, not the size. The X segment excludes it; the base L7 is kept unchanged (manifest).
4. `evaluate.py` climbs each rep on its own (M14); the fair protocol needs the level-synchronous mode of 8.3.
5. INDUCE is not in the third chain (plan step 7), so its chain2 horizons stay on the staged, non-fair protocol.
6. The new families' level tables (sections 3-5) are ESTIMATED; only step 6 places them. If a table is too steep for a
   sonnet/medium builder to generate inside R1 at levels 11-12, the table ends there and says so (R1), not resized by guess.
   LOGIC2 is the likeliest case: Haiku low already solves 9 x 9 LOGIC grids (M2) and LOGIC could not generate past
   10 x 10, so LOGIC2's separation must come from sigma and the search class; if Haiku low passes every offered level,
   section 9 applies (recorded as not separating Haiku low, left out of step 7).
