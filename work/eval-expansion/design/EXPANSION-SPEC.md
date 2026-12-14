# Eval expansion: design spec (step 2, revised after review)

Repo root `/home/user/Token-Evaluator-`. Branch `claude/eager-brahmagupta-eafxl0`. Written 2026-12-14 (step 2, opus/high
subagent); revised the same day after `work/eval-expansion/design/EXPANSION-REVIEW.md` (4 BLOCKER, 17 SHOULD, 9 NIT;
answers in section 16). Binding brief for step 3 (build), step 6 (calibration) and step 7 (third chain). Where it says
MUST it is binding. It extends `work/hardest-evals/design/BUILD-SPEC.md`: sections 2, 3, 5, 6, 10 and 11 stay in force
except where section 2.1 below amends them, openly.

Labels: **MEASURED** = from a file in this repository or from an offline computation that ran (source given);
**ESTIMATED** = a design guess or a calculation on guessed inputs. No model name appears in any code identifier.

User request (verbatim, `work/eval-expansion/handoff/context/request.md`): "Give COUNT, LOGIC and SPEC the INDUCE treatment.
Use UNLOCK and GAME. Do the probe for suite v3. We should expand tasks and difficulty of tests greatly. We should have fair
suite exam separations for every model in order to have usable data for this goal. Let's make sure our tests also measure
accuracy and precision, not just speed."

## 1. What was measured (the facts this design rests on)

Setting order used in every row of eight: Haiku 5.5 low, Haiku 5.5 max, Sonnet 5.5 medium, Opus 5.5 high, Sonnet 5.5 max,
Fable 5.2 high, Opus 5.5 max, Fable 5.2 max.

| # | Fact | Source |
|---|---|---|
| M1 | COUNT: every setting from Sonnet medium up stops at L5 (family 9: 4 letters, length 66, 7 blocks); every call they made at L6 (length 99) timed out. Haiku low and max L4. | MEASURED, RESULTS.md section 15, first chain table and Findings |
| M2 | LOGIC: Haiku low L6 (family 13 = 9 houses x 9 categories); Sonnet medium passed the top L8 (family 15 = 10 x 10); stronger settings only "assumed". | MEASURED, RESULTS.md 15; sizes from `ladder.py show --family logic` |
| M3 | SPEC: Haiku low passed the top L9 (family 13 = 1,342 rules); nobody else ran it. | MEASURED, RESULTS.md 15; `fam_spec.knobs(13)` |
| M4 | INDUCE second regime: Haiku low L4, base settings above Haiku all L6, every Max setting L8, then timeout at L9. | MEASURED, RESULTS.md 15, second chain |
| M5 | UNLOCK horizons 3 3 4 3 5 5 3* 5* (* = levels below the start ASSUMED: Opus max started at L4, Fable max at L6). The wall is L4 to L6, not L8: every failed call of the five settings above Sonnet medium was a timeout. Haiku low (2 tries): L1 2/2, L2 2/2, L3 1/2, L4 0/2, L5 0/2. | MEASURED, `chain4.py report --out work/hardest-evals/probes/chain2`; call files `probes/chain2/*/unlock/answers/*/calls/*.json` |
| M6 | GAME horizons 2 5 0 7 4 7* 7* 7* (* = Fable high started at L7, Opus max and Fable max at L8; lower levels ASSUMED). All four settings that reached L8 timed out there. Haiku low (2 tries): L1 1/2, L2 1/2, L3 0/2, L4 0/2. | MEASURED, same report and call files |
| M7 | GAME base instances with a shortcut: ladder L7 rep 1 (family 13, seed 1) and ladder L8 rep 2 (family 14, seed 2) both have take set {1, 2, 8}, whose values are periodic with period 10 from n = 1. L7 rep 1 was passed by Opus high and Fable high in 45 s and 56 s. Of the 84 three-element take sets from 1..9, 12 are purely periodic within N = 100-190; none is arithmetic-periodic. | MEASURED offline (this step and the review), `fam_game._table` on `_position(13, 1)`, `_position(14, 2)` |
| M8 | Longest full prompt (header included), max over seeds 1-3 and ladder L1-L8: UNLOCK 2,471 (at L8); GAME 1,790 (at L6/L7; L8 is 1,680). Longest reference answer at L8: UNLOCK 23, GAME 14 characters. | MEASURED offline, `ladder.full_prompt`, `reference()` |
| M9 | UNLOCK search size T (`meta["T"]`), seeds 1-3: L3 1,905-3,090; L4 19,725-24,425; L5 34,060-42,520; L6 262,260-481,170; L8 1,246,012-1,712,286. L3 is family 4: 4 inputs, range 0..14, 5 gates. | MEASURED offline, `ladder.instance("unlock", L, rep)["meta"]`, `fam_unlock.knobs(4)` |
| M10 | GAME table work W (definition 6.2), seeds 1-3: L2 657-739; L3 849-1,388; L4 2,044-2,387; L6 7,122-8,535; L8 25,589-29,744. L2 is family 8: 6 heaps, N = 50, take set of 3 from 1..9, splitting. | MEASURED offline, `fam_game._table` on the generated instances, `fam_game.knobs(8)` |
| M11 | Timeouts: 33 of 214 calls (first chain), 19 of 117 (second). Timeout share of failed calls, both chains, in setting order: 3/47, 7/9, 7/19, 7/10, 8/8, 6/8 (+1 spending cut-off), 8/8, 6/6. 26 of 216 passes took over 600 s. | MEASURED, `probes/chain*/*/*/runs.jsonl` and call files (review) |
| M12 | Mean cost of a finished call, both chains, in setting order: $0.027, $0.105, $0.457, $0.803, $0.738, $2.671 (excluding the $8.51 JOIN L8 spending cut-off; with it $3.06), $0.334 (2 calls), $1.276. Cost per call roughly doubles per level near a setting's break. | MEASURED, call files |
| M13 | Per-call ceilings (90th-percentile tokens/s x 1,200 s x output price): Haiku $0.18, Sonnet $2.58, Opus $3.60, Fable $6.48. A timed-out call reports no cost and is charged at the ceiling. | ESTIMATED by rule, `chain4.py` CEILING (rates MEASURED on 64 calls) |
| M14 | The staged chain is not fair for this goal: start levels differ by setting, levels below the start are "assumed", tries are 1 to 3, the stop rule is 2 for Haiku low and 1 for the rest, and `evaluate.py` climbs each rep separately. | MEASURED, `chain4.py` STAGES, REPS, `decide()`; `evaluate.py do_ladder_run` |
| M15 | Suite v3 probe v3-cal-1 (30 runs, $1.47): definition-audit, bugfix-library and csv-merge-notools were passed 3/3 by both Haiku low and Sonnet medium; definition-audit-notools (Haiku low 1/3, precision misses to the cent) and bugfix-library-notools (2/3) separate. | MEASURED, `calibration/v3-cal-1/VERDICT.md` |

Consequence: COUNT and UNLOCK/GAME at their tops measure mostly what finishes in 20 minutes (M1, M5, M6, M11). The new
work raises difficulty by STRUCTURE at bounded work, records speed beside the score, and runs every setting on the same
levels.

## 2. Common rules for all new work (binding)

- R1 All BUILD-SPEC 2 module rules hold (Python 3.8, stdlib, `rng.R` only, deterministic, byte-identical on 3.11-3.13,
  `generate` under 60 s and 1.5 GB for every offered level). A level whose `generate` misses that on any of seeds 1-3
  is not offered: the table ends below it and the docstring says so (as INDUCE at family level 30). Where a generator
  needs sub-seeds, it uses `r.child("try", i)` for i = 0, 1, ... up to the stated maximum, then R1 applies.
- R2 One exact stated meaning per operation; the hypothesis class stated in full; the key certified; difficulty from
  size and structure as amended in 2.1, never from wording, hidden information or a shorter time limit; nothing tuned
  on a stronger model's answers.
- R3 Level tables are FIXED by the formulas in this file. Step 6 sets only OFFSET (sections 3-5) or extends a table by
  its own formula; it never reshapes a table. Within one family or segment the prompt wording is identical at every
  level apart from the instance data and the sentences that state which constraint classes are present.
- R4 Every family exports the additions of 8.3 (`score`, `work`); `check()` stays and MUST equal `right == Q`.
- R5 New families are new modules (`fam_count2.py`, `fam_logic2.py`, `fam_spec2.py`); `fam_count.py`, `fam_logic.py`,
  `fam_spec.py` are not edited. UNLOCK and GAME get a new regime in their modules at family levels that do not exist
  today (21+ and 31+); their existing levels stay byte-identical (manifest C0 proves it).
- R6 Names `count2`, `logic2`, `spec2` (NAME and file suffix). Titles and SKILL strings name the task, never a model.

### 2.1 Amendments to BUILD-SPEC 10 and 11 (stated openly; the orchestrator records them with `tbr.py decision`)

| # | BUILD-SPEC says | This spec does | Why (user's words it serves) | Limit |
|---|---|---|---|---|
| A1 | 11: "difficulty set by size only" | new families add operation classes (as INDUCE's second regime already did); X segments raise difficulty by STRUCTURE at a FIXED size (6.1) | "expand tasks and difficulty of tests greatly"; "accuracy and precision, not just speed" | structure classes are fixed here before any model sees them; never wording |
| A2 | 11: window "from the Haiku 5.5 low probe only" | unchanged in substance: OFFSETs from the step-6 Haiku low calibration; the X sizes from Haiku low's MEASURED base horizons (M5, M6), not from any other setting | - | no stronger setting's result places a window or a size |
| A3 | 11: "nothing tuned on a stronger model's answers" | after step 7, a pre-registered resize (section 9) and the X5+ trigger (6.2, 6.3) are decided from counts of all eight settings (horizons, outcome kinds) | "fair suite exam separations for every model" | counts only, never answer content; rules fixed in this file now; every resize is a new version name |
| A4 | 10: staged chain, assumed levels, stop 2 vs 1, 1-3 tries | the fair protocol of section 7 (all start at L1/L9, same stop rule, 2+1 tries) | "fair suite exam separations for every model" | - |
| A5 | 1: "no partial credit" | pass/fail still uses `right == Q`; partial scores are reported beside it, never used for a horizon | "measure accuracy and precision" | - |

## 3. COUNT2: counting under symmetry and quotas (builder A: sonnet/medium)

**INDUCE treatment.** COUNT (M1) grows only the string length, so its top measures how long exact addition takes.
COUNT2 keeps the task form (count words that avoid forbidden blocks, exact integers) and adds NEW operation classes:
circular reading (wrap-around), counting up to rotation, and letter quotas. Length n stays at most 30 within levels 1-12.

**Task (stated in the prompt, every definition once).** Words of length n over the first k letters of `ABCDE`. A set B of
forbidden blocks (length 2 to Lmax). Three counts are asked, always all three, in this order:
1. LINE: words w1..wn in which no block occurs as consecutive letters (overlaps included).
2. RING: words w1..wn such that, reading around a circle (wn is followed by w1), no block occurs starting at any
   position, including blocks that cross from wn to w1. Rotations are counted separately.
3. NECKLACE: RING words counted up to rotation (a word and all its rotations count once).

Quotas (stated only at levels that have them; they apply to all three counts): Q1 (from family level 4) letter A occurs
exactly qA times; Q2 (from family level 9) also letter B occurs exactly qB times. Every instance: n >= 2 x Lmax; COUNT's
block rules (no block contains another; from level 3 one of length >= 3; from level 4 one overlapping pair and one
self-overlapping block); every count >= 2 and the three counts pairwise different, else redraw with the next sub-seed
(at most 200, then R1).

**Answer.** `ANSWER: <line> | <ring> | <necklace>`; each field a whole number; spaces, `,` `_` separators and wrapping
backticks tolerated; exactly three `|`-separated fields, else unreadable. Prompt example `ANSWER: 123456 | 7890 | 321`
with a sentence that it only shows the form.

**Level table (FIXED; only OFFSET is set in step 6).**

| fam L | k | n | blocks | Lmax | quotas | divisors of n |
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
| L > 12 | 5 | the smallest number >= previous n + 2 with at least 4 divisors | previous + 1, at most 10 | 5 | A, B | |

Quota values: drawn by the seed with n/(2k) <= q <= n/k and at least one divisor d < n of n with d x q / n whole.

**Key (generator, primary method).** Fix the first Lmax - 1 letters (the head); run an Aho-Corasick automaton DP over
positions Lmax..n with state (automaton state, count of A, count of B), where the head's own letters are already counted
in the quota state and checked for blocks; LINE sums over all ends; RING additionally checks, for each end, the joined
string tail + head (the last Lmax - 1 letters followed by the head) for blocks that cross the join. NECKLACE by Burnside:
(1/n) x sum over divisors d of n of phi(n/d) x P(d), where P(d) = number of words u of length d whose infinite repetition
avoids every block and has quota counts qA x d / n (and qB x d / n), 0 when not whole; P(d) = RING(d) computed the same
way for d >= Lmax - 1, and by enumerating all k^d words u with the infinite repetition checked for d < Lmax - 1. Assert
the Burnside sum divides exactly. `work(key)` = (automaton states) x (quota states) x (heads) x n x k, printed with the
generate time (MEASURED) per level in the docstring.

**Two-way check (`selfcheck`).** (1) the primary method; (2) brute force over all k^n words with explicit rotation orbits
whenever k^n <= 2,000,000; (3) a weighted de Bruijn trace (order Lmax - 1, start vector carrying the head's quota
weights) for LINE, RING and every P(d) whenever k^(Lmax-1) <= 256.

**Wrong answers.** RING given as LINE; NECKLACE = RING // n; quota ignored in NECKLACE only (if that changes it); RING
with the wrap checked for blocks of length 2 only (if different). Each MUST score < 1.0.

**Grader.** Q = 3; sub i right iff the integer equals the key exactly; `score = right / 3`. Tolerance exact (integers).
Each numeric sub-answer records `rel_err = |given - key| / max(1, |key|)`.

**Why a stronger model gets further.** Size grows the state space (automaton states x quota states x heads) and the
Burnside terms: working memory for a large exact table and bookkeeping across three linked counts. Structure (wrap,
rotation classes, periodic words with quotas) stresses insight: a weaker model divides RING by n, forgets periodic
fixed words, or checks the wrap for one block length only, and gets 1/3 or 2/3.

## 4. LOGIC2: grid logic with non-binary clues and forced search (builder B: sonnet/medium)

**INDUCE treatment.** LOGIC (M2) is solved to 10 x 10 by propagation over pairwise clues. LOGIC2 keeps the task form
(n houses in a row, m categories, distinct value words, unique arrangement, JSON answer) and replaces most clues by NEW
classes that are ternary, counting or logical, with a stated minimum amount of hypothetical reasoning.

**Clue classes (each defined once in exact words in the prompt).** Base clues = the nine LOGIC forms with their LOGIC
meanings, printed in the same definition list.

| class | text | meaning | parameter range | weight |
|---|---|---|---|---|
| P parity | `X is in an odd-numbered house` / `... even-numbered house` | parity of h(X) | - | 1 |
| A far | `X and Y are at least d houses apart` | abs(h(X) - h(Y)) >= d | 2 <= d <= n - 2 | 2 |
| S sum | `the house numbers of X and Y add up to s` | h(X) + h(Y) = s (may share a house) | 4 <= s <= 2n - 2 | 2 |
| B between | `Y is somewhere between X and Z` | h(X) < h(Y) < h(Z) or h(Z) < h(Y) < h(X) | - | 2 |
| C count | `exactly c of X, Y, Z are to the left of W` | number of the three with h < h(W) equals c | c in 0..3 | 2 |
| E either | `exactly one of these is true: <base clue>; <base clue>` | XOR | base forms same, diff, left, dleft, next, notnext, one | 1 |
| I if | `if <base clue>, then <base clue>` | not first, or second | same base forms as E | 1 |

The range limits exclude pinning shortcuts (S with s in {2, 3, 2n-1, 2n}, A with d >= n - 1). `X is in house k` and `X
is not in house k` never appear inside E or I; the last column of the table below counts every `is in house` clue.

**Search classes (generator's propagator).** g0: generalized arc consistency of every clue over the house sets plus
naked/hidden singles per category, to a fixed point, solves the puzzle. g1: not g0, but repeated failed-literal probing
(assume "value v in house h", run g0; a contradiction removes that pair) to a fixed point solves it. g2: not g1.

**Level table (FIXED; only OFFSET is set in step 6).** sigma = minimum share of clues from the new classes.

| fam L | n | m | sigma | new classes allowed | min search class | max `is in house` |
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
| L > 12 | +1 to n and m in turn (n first) | | 0.8 | all | g2 | 0 |

**g2 fallback (pre-registered).** Builder B measures offline in step 3 the share of minimal 7 x 7 and 8 x 8 puzzles that
are g2 (MEASURED, in the docstring). If fewer than 1 in 40 tries yields g2 at a level, that level instead demands
"g1 needing at least 3 rounds of probing" (`meta["search_class"] = "g1r3"`), and the docstring says so. Decided in
step 3, before any model sees LOGIC2.

**Build.** Random solution; draw true clues by the weights (redraw a clue implied by g0 propagation of those already
chosen); add until exactly one solution (bitmask domains with per-clue support tables, propagation, DFS, count up to 2);
remove every clue whose removal keeps exactly one solution (one pass in seeded order: minimal); check sigma and the
search class; else the next sub-seed (at most 40, then R1).

**Answer.** As LOGIC: `ANSWER: [["..", ...], ...]`, n houses from house 1, each with its m values in the prompt's
category order; LOGIC's tolerant parser. Unreadable or wrong shape: score 0.

**Wrong answers.** Two values of one category swapped (score (m-1)/m); two whole houses swapped (score 0); the unique
solution under one misread class where it differs (B inclusive; C counting the same house as left; A read "exactly d";
I read "if and only if").

**Grader.** Q = m: category c is right iff every house holds its correct value of c; `score = right / m`. Diagnostic:
`cells_right / (n x m)`. Exact.

**Why a stronger model gets further.** Ternary and counting clues cannot be used by pairwise elimination, so several
candidate placements must be held at once; g1/g2 force case analysis with refutation (nested at g2) on grids up to
10 x 10: working memory and systematic search.

## 5. SPEC2: specification with control flow and hidden state (builder C: sonnet/medium)

**INDUCE treatment.** SPEC (M3) grows straight-line rules; Haiku low writes 1,342 of them correctly. SPEC2 keeps the task
form (`transform(rec)` from numbered rules, no running, hidden records), the same record (`qty`, `price`, `score` int;
`name`, `code` str; `tags` list of str; `vip` bool; `region` str) and SPEC's preamble meanings, drops SPEC's control rules
(`skip the next j rules`, `stop`), and adds NEW classes whose effect depends on control flow and state:

| class | text form (exact, in the preamble) | meaning |
|---|---|---|
| T tag loop | `For each tag, in order: if <tag condition>, <tag action>.` | builds a new list from the old one, reading the old list from first to last; tag conditions: starts with, ends with, length at least/at most, contains letter, is one of; actions: uppercase it, replace it by w, remove it (not copied), append s to it, keep it once (copied only if an equal tag is not already in the NEW list) |
| O original | `the original <field>` inside any condition | the value the field had when `transform` was called |
| G group | `Rules a to b form a group: only the first rule of the group whose condition is true is applied.` | stated once, before rule a; the others in the group change nothing; a rule without condition is true |
| R repeat | `Repeat rules a to b, in order, while <condition>, at most r rounds.` | stated once, before rule a; rules a..b are applied ONLY by the repeat, at the position of rule a; the condition is checked before each round; stop after r rounds even if still true |
| K counter | `add j to the counter`, `the counter is at least c`, `set qty to the counter` | one integer per call of `transform`, starting at 0, kept across repeat rounds, not part of the result |
| X expression | `set <int field> to <field> * a + <field> // b - c`; `set code to the first c letters of name followed by the last digit of qty` | SPEC's `//` and `%` meanings; the last digit of qty is abs(qty) % 10 |

A group member is one rule. A group may stand inside a repeat body (that is "nesting"); a repeat never stands inside a
group or another repeat.

**Level table (FIXED; only OFFSET is set in step 6).** K rules; "groups in repeats" = groups placed inside a repeat body.

| fam L | K | tag loops | original refs | groups (size) | repeats (r <=) | groups in repeats | counter rules | X rules |
|---|---|---|---|---|---|---|---|---|
| 1 | 6 | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| 2 | 9 | 1 | 1 | 0 | 0 | 0 | 0 | 1 |
| 3 | 13 | 2 | 1 | 1 (3) | 0 | 0 | 0 | 2 |
| 4 | 18 | 2 | 2 | 1 (3) | 0 | 0 | 2 | 2 |
| 5 | 25 | 3 | 2 | 1 (4) | 1 (3) | 0 | 3 | 3 |
| 6 | 34 | 4 | 3 | 2 (4) | 1 (3) | 0 | 4 | 3 |
| 7 | 46 | 5 | 4 | 2 (4) | 2 (4) | 1 | 5 | 4 |
| 8 | 62 | 7 | 5 | 3 (5) | 2 (4) | 1 | 6 | 5 |
| 9 | 84 | 9 | 6 | 4 (5) | 3 (5) | 2 | 8 | 6 |
| 10 | 113 | 12 | 8 | 5 (5) | 3 (5) | 2 | 10 | 8 |
| 11 | 152 | 16 | 10 | 6 (6) | 4 (6) | 3 | 12 | 10 |
| 12 | 205 | 20 | 12 | 8 (6) | 5 (6) | 4 | 15 | 12 |
| L > 12 | x1.35 rounded | x1.35 | x1.35 | x1.35 | +1 | +1 | x1.35 | x1.35 |

**Hidden tests and coverage (MUST, asserted while generating).** 300 records (max(300, K) above level 12). Everything
SPEC asserts, plus: every group member is the first true member on some test and is not applied (an earlier member true)
on another; every repeat runs 0, 1 and at least 2 rounds on some tests and stops at the cap with its condition still true
on some test; every tag-loop condition is true for some tag and false for another, and its action changes some output;
every counter threshold moved by one changes some output; every `original` reference differs from the current value on
some test where that changes the output. A structure that cannot be covered is regenerated.

**Answer.** ANSWER_KIND `"code"`: the last python block defining `transform`; run as SPEC (child `python3 -I`, 20 s for
all tests, outputs compared exactly including types).

**Wrong answers.** A group read as "apply every true member"; a repeat as do-while; a tag loop removing from the list it
reads; `original` read as current; one threshold off by one. Each where it changes some test.

**Grader.** Q = number of hidden tests; a test is right iff the returned dict equals the expected exactly;
`score = right / Q`. No load, no `transform`, or over 20 s: score 0, `wrong_kind` `code-error` or `code-timeout`.
Diagnostic: per-field share right. Exact.

**Why a stronger model gets further, and the risk.** The stress is state not written in the rules' order (which member
fired, rounds run, the counter, original values, a list rebuilt while read). Risk (review, accepted): each class maps to
one Python construct, so SPEC2 may not separate, as SPEC did not (M3). It is last in step-7 priority (section 12), and
section 9's exit applies.

## 6. UNLOCK and GAME: kept, plus the X segment (harder, not longer) (builder D: sonnet/medium)

### 6.1 What stays, what is added, the size rule

- Ladder L1-L8 of both families stay as they are (byte-identical; manifest items unchanged).
- New: an X SEGMENT at ladder L9-L12 per family, from a new regime of the same module (UNLOCK family levels 21-24,
  GAME 31-34; pre-registered X5+ in 6.2/6.3). The old extension levels (UNLOCK L9 = family 10, GAME L9-L12 = family
  15-18) are no longer used; no record uses them (MEASURED: chain2 has no UNLOCK or GAME level above 8). `chain4.EXT`
  drops `unlock` and `game`.
- Every setting enters the X segment, whatever it did at L1-L8 (section 7: the stop rule restarts at L9).
- SIZE RULE (A2, from Haiku low only): every X level of a family uses, for seed s, the size knobs of the base level that
  Haiku 5.5 low last passed in its MEASURED 2-try record (M5, M6): UNLOCK base L3 (family 4: 4 inputs, range 0..14,
  5 gates, D = 50,625); GAME base L2 (family 8: 6 heaps, N = 50, take set of 3 from 1..9, splitting, largest heap = N
  exactly). The size is the same at X1..X4; only structure differs. Haiku low then meets X1 one structure step above its
  last pass, which mirrors the OFFSET rule (ladder L3 = Haiku low's last pass).
- LENGTH BOUND (MUST, check4 C10, per seed 1-3, every X level):

| family | knobs | full prompt chars | reference answer chars | work(key) |
|---|---|---|---|---|
| UNLOCK | identical at X1..X4: (4, 14, 5) | <= 2,471 (longest base prompt, M8) and <= prompt(X1) + 150 | <= 23 | T <= 19,725 (the smallest T of base L4, M9: never as large a search as the next base level) |
| GAME | identical at X1..X4: (6, 50, 3, split) | <= 1,790 (longest base prompt, M8) and <= prompt(X1) + 150 | <= 14 | W <= 849 (smallest W of base L3, M10) and within +-10 % of W(X1) |

  The +150 leaves room for the per-level structure sentences R3 allows (GAME's 118-character no-move sentence at X3).
  MEASURED feasibility: base GAME L2 prompts with that sentence are 1,758-1,764 characters (M8 data), so X3 fits 1,790.

### 6.2 GAME X (family levels 31+)

`work(key)` (GAME) = sum for n = 0 .. N of the number of legal moves on one heap of n stones (takes in the set with
t <= n, plus unequal splits). With the largest heap = N = 50 this is about 735-750 for every take set (ESTIMATED from the
formula: 600 split options plus about 135-150 takes).

Fixed at all X levels: GAME's rules text and answer form, the size of 6.1, exactly ONE winning move, heap sizes distinct
in [25, 50] with one heap of exactly 50, `diag.periodic` recorded. Steps (each keeps the earlier ones):

| X | ladder | family | added structure |
|---|---|---|---|
| X1 | L9 | 31 | APERIODIC: no (preperiod p0, period p) with p0 + 2p <= N + 1 fits g(0..N). Deliberately conservative: it rejects every purely periodic set of M7 and a few more by chance tail matches. |
| X2 | L10 | 32 | DECOYS >= 2. A decoy under misreading mi is a move legal under BOTH the real rules and mi that does not win, yet leaves value 0 under mi's values. m1: values with takes only (no splits); m2: splits into equal parts also allowed; m3: "take any number from 1 to the largest in the set". |
| X3 | L11 | 33 | DECOYS >= 3, the take set does not contain 1 (heaps with no move stay: the existing sentence), the winning move is a split |
| X4 | L12 | 34 | DECOYS >= 4, every heap has value >= 2 and no two heaps have equal value (no pair cancels) |

Pre-registered X5+ (A3), used only if 4 or more settings pass X4 in step 7, or Haiku low passes X1-X4 in step 6; then a
new version `game-xb` adds, at the same size: X5 the winning split has both parts > N/4; X6 decoys >= 6 with at least one
under each of m1-m3; then the table ends. Decoys measure rule fidelity, not depth; X5 raises the move search.

Key and checks: the three GAME ways (Grundy DP, separately written recursive Grundy, plain win/lose search on the real
position when feasible, else on three scaled siblings with the same rules) MUST agree on the set of winning moves;
aperiodicity, decoys and bounds re-checked in `selfcheck`; at most 400 sub-seeds per (level, seed), then R1. Wrong
answers: one decoy of each misreading present, a legal losing move in another heap, an illegal take. Grader: Q = 1;
`wrong_kind` in tie order `decoy-m1`, `decoy-m2`, `decoy-m3`, `legal-losing`, `illegal`, `unreadable` (never shown).

Why stronger gets further: the value table must actually be built (no period to spot) under exact rules, with plausible
misreadings giving answers that look right; the size is one Haiku low passes.

### 6.3 UNLOCK X (family levels 21+)

`work(key)` (UNLOCK) = `meta["T"]` (partial assignments visited by the exact depth-first count, as today).

Fixed at all X levels: the size of 6.1; the prompt of UNLOCK with one changed sentence at every X level: "Exactly one
input in this range makes it return True". Layout: front blocks = min(k - ceil(k/2), v - 1) = 2 (first block brings two
inputs), final blocks = k - 2 = 3 (base: 3 front, 2 final). Base invariants in the X regime:

| base invariant (`fam_unlock.py`) | X regime |
|---|---|
| 1 to 3 passing inputs | REPLACED: exactly 1 |
| front gates stricter towards the end (last 1/10-1/25) | kept at X1-X2; REPLACED at X3+: every front gate passes 1/5 to 1/3 of what reaches it |
| every gate passes 1/40 to 1/2; involves >= 2 inputs; every input feeds >= 2 gates | kept |
| final blocks >= ceil(k/3) | REPLACED: final blocks = 3 = k - 2 |
| front survivors <= NCAP = 30,000; forward-solver success chance <= 1/4 | kept |
| product of two inputs (family >= 4); loop and if/else (family >= 5) | product kept; loop and if/else added at X4 |
| all values within +-10^6, `%` and `//` on non-negative numbers | kept |

| X | ladder | family | added structure |
|---|---|---|---|
| X1 | L9 | 21 | the layout above (more pure checks at the end) |
| X2 | L10 | 22 | NEAR-UNLOCKS >= 3: inputs that pass every gate except the last (counted exactly) |
| X3 | L11 | 23 | flat front (table above), near-unlocks >= 6 |
| X4 | L12 | 24 | every gate condition reads both s and t; one loop and one if/else; near-unlocks >= 10 |

At most 400 sub-seeds per (level, seed), then R1. Pre-registered X5+ (A3, same trigger as GAME), version `unlock-xb`:
X5 near-unlocks >= 15 and at least 2 inputs that fail only the second-last gate; then the table ends.

Two-way checks: UNLOCK's (closure interpreter vs exec of the rendered text vs the checked interpreter; brute force through
the exec'd text, D = 50,625 <= 200,000 so always), plus the exact counts of passing inputs (= 1) and near-unlocks. Wrong
answers: two near-unlocks; the passing input with one value moved by 1 mod (R+1); an out-of-range input. Grader: Q = 1;
`wrong_kind` `near-unlock`, `early-fail` (with `gates_passed` / k), `out-of-range`, `unreadable`.

Why stronger gets further: no larger search than base L3, but the deciding information sits in the last gates and decoys
pass almost everything: backward reasoning through the state wins, forward guessing loses.

## 7. Fairness rule (binding for step 7)

| item | rule |
|---|---|
| settings | the eight of section 1, in `chain4.py` STAGES order |
| instances | identical for every setting: ladder level L, try t uses rep t (seeds 1, 2, 3) of the current EPOCH |
| levels | every setting starts every segment at its first level: L1, or L9 for an X segment. Nothing is "assumed". The levels above 8 are fixed for all before step 7 (`preverify`, section 10); a level that does not verify is dropped for everyone |
| tries (variant 7a) | tries 1 and 2 run in parallel at every level; try 3 runs only if exactly one of them passed. The pass decision is identical to "2 of 3" (two agreeing tries cannot be overturned). Same for every setting |
| parallelism | 3 calls in flight per setting and family at most; `parallel` recorded |
| time | 1,200 s per call for every setting (as both earlier chains) |
| per-call cap | same rule for all: spending limit = 1.5 x ceiling(model, 1,200 s) + prompt allowance (`chain4.py`); it is expected (ESTIMATED from p90 rates) to bind only after the time limit; no output-token override for any setting |
| try passed | `right == Q` (before any rounding), whatever the outcome kind (an `output-limit` call with all sub-answers right passes) |
| level passed | 2 passed tries |
| horizon | per segment: the last level L such that every level from the segment's first to L passed (0 or "X0" if the first failed). UNLOCK and GAME report base (L1-L8) and X (L9-L12) apart. Fair horizons come only from `chain4.py report`, never from `ladder.horizon_rows` or `evaluate.py summarize` |
| timeout | a failed try: score 0, outcome `timeout` |
| model refusal | a failed try: score 0, outcome `refused`, `refused_by: model` |
| service refusal (usage or model limit, e.g. MEASURED "You've hit your Fable limit"; overload after one retry) | NOT a try: written to `calls/<id>.refused-<n>.json`, never as the reply file; resume calls it again. A level waiting on one is `incomplete`; a horizon resting on it is printed `>= L` |
| infrastructure error | retried once at once, then the run is an error and resumes on rerun (as today) |
| stop | per (setting, family, segment): after the first failed level, the levels above it in that segment are not run (`skipped: stop`); the same for every setting. The X segment starts anyway |
| budget | deferral is per SEGMENT for all eight settings together; a segment once started runs for all eight; a hard ceiling hit inside it marks the remaining levels `incomplete: budget` (section 12) |
| order | segment by segment in the priority of section 12; inside a segment the settings cheapest first, in parallel; inside a family level by level |
| reuse | a call on disk with the same model, effort, task id, family level, rep, timeout and prompt sha256 is reused and marked `reused`. For chain2 calls (UNLOCK and GAME L1-L8, reps 1-2) the hash comes from `manifest.json` (C0 proves L1-L8 unchanged) and the timeout from chain2's command line in `chain.log` (1,200 s) |

## 8. Scoring: accuracy and precision apart from speed

### 8.1 Score and outcome kinds (one per call)

`score` = right / Q, stored with 4 decimals; pass is decided on `right == Q` before rounding (A5: partial scores are
reported, never used for a horizon). Q: COUNT2 3, LOGIC2 m, SPEC2 number of hidden tests, UNLOCK 1, GAME 1. Every
tolerance is EXACT: no family here has a real-valued answer. The `tol` field exists for a later family.

| kind (first that applies) | when | score |
|---|---|---|
| `refused` | service refusal (not a try) or model refusal (stop reason reported as a refusal by the CLI) | none / 0 |
| `timeout` | the 1,200 s limit ended the call | 0 |
| `output-limit` | the call ended at the spending limit (CLI subtype contains "budget") or the output token limit | graded on the text received |
| `correct` | graded, right == Q | 1 |
| `partial` | graded, 0 < right < Q: the call returned within the limits, its answer was readable, at least one sub-answer right and one wrong. Only when Q >= 2; never for UNLOCK or GAME | right / Q |
| `wrong` | graded, right == 0, with `wrong_kind` (`unreadable` when no ANSWER line / code block or the parser rejects it) | 0 |

### 8.2 Record fields (chain4.py and evaluate.py write these; schema tag `t4rec/2`)

Per call, `calls/<id>.json` (added to the existing fields; existing fields keep their meaning):

| field | type | meaning |
|---|---|---|
| `schema` | str | `t4rec/2` |
| `family`, `level`, `fam_level`, `segment` | str, int, int, str | task; `segment` `base` or `x` |
| `rep`, `try`, `tiebreak` | str, int, bool | `try` 1-3 (= rep); `tiebreak` true for a third try |
| `model`, `effort`, `parallel` | str, str, int | setting asked for (`actual_model`, `model_mismatch` as today) |
| `epoch`, `prompt_sha256`, `timeout_s`, `max_usd` | str, str, int, float | what makes a call reusable |
| `outcome`, `refused_by`, `attempt`, `refused_at` | str, str or null, int, str or null | 8.1; service refusals numbered and timed |
| `score`, `sub_total`, `sub_right` | float or null, int, int | null only for a service refusal |
| `sub` | list of 0/1 | per sub-answer (COUNT2, LOGIC2; SPEC2 stores only `sub_right` and `diag.field_share`) |
| `parsed` | list | the model's own normalised sub-answers (COUNT2 numbers, LOGIC2 categories, UNLOCK input, GAME move; SPEC2 none); never the key |
| `wrong_kind` | str or null | family kind, never an expected value |
| `num` | list | per numeric sub-answer `{"i", "rel_err", "within_tol", "close"}`; `close` = rel_err <= 1e-3 |
| `diag` | dict | `cells_right`, `field_share`, `gates_passed`, `decoy`, `periodic` |
| `wall_s`, `api_s` | float | seconds |
| `output_tokens`, `thinking_tokens`, `input_tokens` | int | usage |
| `cost_usd` | float or null | MEASURED only; stays null for a timed-out call, so `_sum_calls` counts it in `cost_unknown_calls` and `chain4.spent` charges it as ESTIMATED |
| `cost_ceiling_usd`, `cost_estimated` | float, bool | the ceiling for this call; true when the call reported no cost |
| `reused` | bool | taken from an earlier chain |

Per run record in `runs.jsonl` (added; `tasks` stays 1.0/0.0 = passed, so existing readers keep working):
`protocol` (`fair`), `task_score` {id: score}, `task_outcome` {id: kind}, `task_sub` {id: [right, total]}.

### 8.3 Interface additions (no existing signature changes)

- Family module, optional: `score(key, answer) -> (right, Q, dict)` (dict: `sub`, `parsed`, `wrong_kind`, `num`, `diag`;
  never the expected value); `work(key) -> int`. Without `score`: right = 1 if `check` passes, Q = 1.
- `ladder.py`: `score_reply(fam, level, rep, reply) -> dict` (never raises); `grade-one ... --json` prints it; plain
  `grade-one` unchanged. `parse_id` and `evaluate.py`'s own `_ID_RE` (used by `summarize`) accept
  `^([a-z][a-z0-9]*)-L(\d+)$`. `FAMILIES` gains `count2`, `logic2`, `spec2` at the end; `OFFSET` gains them (0 until step 6).
  New `XBASE = {"unlock": 21, "game": 31}`: for these, `fam_level(f, L) = XBASE[f] + L - 9` when L >= 9.
  `manifest_items` covers, as additions, levels 1-12 of `count2`, `logic2`, `spec2` and levels 9-12 of `unlock`, `game`
  (a per-family `MANIFEST_TOP`); existing items unchanged.
- `grade4.py`: unchanged.
- `evaluate.py` (ladder mode): `grade-one --json`, outcome classification, the fields above, refusal files (7),
  `SERVICE_REFUSAL_PATTERNS` starting with the MEASURED Fable-limit message, `--reps 2` then `--reps 3` reuse.
- `chain4.py`: `--protocol fair` (default stays `staged`, so `probes/chain` and `probes/chain2` report as before).
  Fair mode runs one evaluate.py call per level and try round: folder `OUT/<stage>/<family>/L<k>/`, `--reps 2 --parallel 2
  --levels k-k --ladder-stop 0`, then `--reps 3` on a split; it decides pass and the next level itself. `preverify` runs
  every family selfcheck and solver hook (`count_solutions`, `check_guarantee`, `near_unlocks`, `period_free`, `decoys`,
  `search_class`) on every level above 8 for seeds 1-3 and writes `verified.json`. `report` prints 8.4; `spent` unchanged.

### 8.4 How it is reported (chain4.py report, fair protocol; step 9 writes RESULTS from it)

| measure | definition |
|---|---|
| passes per level | k/n per level run (n = 2 or 3) |
| horizon | section 7 |
| accuracy (pairwise) | for each pair of settings, mean score of each over the levels BOTH ran (tries 1-2): the comparable figure |
| accuracy (common levels) | mean score over the levels all eight ran (confined to the weakest setting's range; said so) |
| accuracy (all) | mean score over every try of the levels the setting ran; NOT comparable across settings (depends on the horizon); labelled so |
| accuracy (answered, conditional) | mean over tries with outcome `correct`, `partial` or `wrong`, with that n printed beside; conditional on finishing in time; `output-limit` tries are left out of it but count for pass |
| precision: spread | per level, max - min of the scores of tries 1-2; mean over levels and share of levels with spread 0 |
| precision: agreement | per level, share of sub-answers given identically (`parsed`) by tries 1-2, right or wrong |
| precision: tolerance misses | numeric sub-answers outside tolerance, and among them the `close` ones (arithmetic slip) |
| outcome counts | correct / partial / wrong (by `wrong_kind`) / timeout / output-limit / refused, each apart |
| speed (beside, never mixed) | median `wall_s` and `thinking_tokens` per level, correct and not-correct tries apart; tokens and cost per correct try |
| GAME base | L7 rep 1 and L8 rep 2 (`diag.periodic`) shown apart |

No figure combines score with seconds or tokens. Every cell carries n. Levels not run are blank, never 0.

## 9. Difficulty target and calibration (steps 6 and after 7)

**Target (per family, per segment).** Among the eight settings, the horizons take at least 3 distinct values. For UNLOCK
and GAME it is met if the base or the X segment meets it. Checked on complete settings only.

**Step 6 (Haiku 5.5 low only; the three earlier calibrations cost $0.70 MEASURED).** COUNT2, LOGIC2, SPEC2: 2 tries per
family level from 1 up, stop after 2 failed levels in a row (passed = at least 1 of 2, as `probes/cal-*`). h = last
family level of the first unbroken run of passes. `OFFSET = max(0, h - 3)`: ladder L3 is Haiku low's last pass and
L4-L12 lie above it (a fixed choice of 12 levels, A3 for the headroom size). If Haiku low passes every level that
generates, extend by formula and calibrate again; if still topped, record "does not separate Haiku low" and leave the
family out of step 7. X segments: 2 tries per X level; record Haiku low's X horizon; if it passes X1-X4, `game-xb` /
`unlock-xb` (6.2, 6.3) before step 7. Then, after the offsets: `ladder.py manifest --write` (old items unchanged),
`chain4.py preverify`, `check4.py` 0 failed (BUILD-SPEC 7.2).

**After step 7, if a family or segment misses the target (A3: pre-registered, counts only).** No rewording. Resize only,
new version name (`count2b`, ...), new manifest items, old records kept; then steps 6 and 7 for it alone.

| case | test | resize |
|---|---|---|
| topped | >= 2 settings pass the top | extend the table by its formula (+4 levels) |
| clustered | >= 6 settings share one horizon h below the top | halve the size step per level from family level h + OFFSET - 1 up |
| time wall | >= half of the failed tries at the settings' break levels are timeouts | fix the size at the level Haiku low last passed and add structure steps instead (the X method) |
| floor | Haiku low fails ladder L1 | lower the offset from a new Haiku low calibration |

## 10. Independent solvers and check4.py (step 3)

### 10.1 Solver rule (BUILD-SPEC 5 plus a claims sheet)

Each solver subagent (opus/high, never the family's builder, never the grader reviewer) receives ONLY: (a) the prompts the
builder exported with `ladder.py show` (family levels 1-16 for the new families, the largest plausible offset + 12;
ladder L1-L12 for UNLOCK and GAME; seeds 1-3); (b) the answer format and score rule of its family (the "Answer" and
"Grader" paragraphs of its section and 8.1); (c) the claims sheet 10.2. It never reads sections 3-6's Key, Build or
Two-way paragraphs and never opens any `fam_*.py`. It solves by a method of its own choosing, stated in its docstring.
A prompt that is ambiguous or wrong is reported with its exact sentence: a finding, fixed in the wording before any
scored run, never worked around.

### 10.2 Claims sheet (definitions of what the solver confirms beyond the answer; no methods)

| family | claims |
|---|---|
| COUNT2 | none beyond the prompt: the three counts as the prompt defines them |
| LOGIC2 | exactly one arrangement satisfies all clues; search class (definitions g0, g1, g2 of section 4, and `g1r3` if used) |
| SPEC2 | none beyond the prompt; the solver's code must score 1.0 on the hidden tests |
| UNLOCK X | exactly one passing input; a near-unlock is an in-range input whose run reaches the last `return False` line of the function and returns False there; their number is at least 3 / 6 / 10 at X2 / X3 / X4 |
| GAME X | exactly one winning move; the aperiodicity test of 6.2 X1; decoys as defined in 6.2 X2 (m1-m3, legal under both rule sets); at X4 every heap value >= 2 and pairwise different |

### 10.3 Solver files

| file | must pass |
|---|---|
| `verify/verify_count2.py` (`solve`) | family levels 1-16, seeds 1-3: all three counts equal the key |
| `verify/verify_logic2.py` (`solve`, `count_solutions`, `search_class`) | family levels 1-16, seeds 1-3; uniqueness on every level; search class agrees wherever the solver computes it in 60 s (at least levels 1-6) |
| `verify/verify_spec2.py` (`solve`) | family levels 1-16, seeds 1-3: score 1.0 |
| `verify/verify_unlock.py` (extended: `near_unlocks`) | ladder L1-L12, seeds 1-3; exactly one passing input on X levels; near-unlock counts as claimed |
| `verify/verify_game.py` (extended: `period_free`, `decoys`) | ladder L1-L12, seeds 1-3; unique winning move, aperiodicity and decoys on X levels |

### 10.4 check4.py additions (offline, 0 failed before step 6 and again after it)

| check | content |
|---|---|
| C0-C9 | as today over 13 families; C1/C2 also via `grade-one --json`; C5 extended to the new families, levels 1-8 |
| C10 length | UNLOCK and GAME ladder L9-L12, seeds 1-3: knobs identical across X levels; prompt, answer and `work` bounds of 6.1; prints the numbers |
| C11 score | every family, levels 1-8 (9-12 with `--slow`), seeds 1-3: reference right == Q; each `wrong()` answer right < Q; a perturbed reference right < Q (COUNT2 +1 on one field: exactly 2 of 3; LOGIC2 two values of one category swapped: exactly m - 1 of m; SPEC2 one rule dropped; UNLOCK one input + 1 mod (R+1); GAME another legal move); 0 <= right <= Q; `check()` ok iff right == Q |
| C12 determinism | `grade-one --json` twice byte-identical; the dict holds no value of the key |
| C13 solvers high | (`--slow`) every solver on its levels above 8, seeds 1-3, 60 s each |
| C8 | `--dry-run` upper bound of the fair protocol = levels x 3 x settings |
| C9 | `chain4.py selftest` covers the fair protocol: 2 tries then a tiebreak only on a split, stop after the first failed level, X entered after a failed L8, service refusal not counted and re-called on resume, timeout counted with null cost, segment-level budget deferral, reuse by sha |

## 11. Build split for step 3

| order | who | work | files |
|---|---|---|---|
| 1 | harness subagent, opus/high | 8.3 for `ladder.py` and `evaluate.py`; selftest_eval.py cases | `tests/tier4-ladder/ladder.py`, `skill/token-budget-runner/scripts/evaluate.py`, `.../selftest_eval.py` |
| 2 (parallel) | builder A, sonnet/medium | COUNT2 (section 3), `score`, `work`, selfcheck; exports prompts of family levels 1-16 to `work/eval-expansion/prompts/count2/` | `tests/tier4-ladder/fam_count2.py` |
| 2 | builder B, sonnet/medium | LOGIC2 (section 4), including the g2 share measurement and fallback decision | `tests/tier4-ladder/fam_logic2.py` |
| 2 | builder C, sonnet/medium | SPEC2 (section 5) | `tests/tier4-ladder/fam_spec2.py` |
| 2 | builder D, sonnet/medium | UNLOCK X (family 21+) and GAME X (family 31+) (section 6), `score` and `work` for both; lower family levels byte-identical | `tests/tier4-ladder/fam_unlock.py`, `fam_game.py` |
| 2 | builder E, sonnet/medium | suite v3 re-make (section 15) | `skill/token-budget-runner/scripts/bench_suite4.py`, `.../selftest_bench3.py` |
| 3 (after each builder) | solver subagents, opus/high, one per family (10.1) | solvers from the exported prompts, the answer/grader paragraphs and the claims sheet | `tests/tier4-ladder/verify/verify_count2.py`, `verify_logic2.py`, `verify_spec2.py`, `verify_unlock.py`, `verify_game.py` |
| 3 | grader reviewer, opus/high (may open `fam_*.py`; never a solver) | reviews each `score()` against 8.1 and its family section; writes C10-C13 | `tests/tier4-ladder/check4.py` |
| 4 | harness subagent, opus/high | `chain4.py --protocol fair`, `preverify`, `report`, selftest; EXT without unlock and game | `tests/tier4-ladder/chain4.py` |
| 5 | orchestrator | `manifest --write` (diff shows additions only), `check4.py` 0 failed, `selftest_eval.py`, `selftest.py`, `selftest_bench3.py` 0 failed | `tests/tier4-ladder/manifest.json` |

Step 3 builds every family and both X segments, although step 7a runs only two segments. A builder never runs `claude`.
Builders cap memory (`ulimit -v 4000000`).

## 12. Step 7 plan: variant 7a (adopted; decision of 2026-12-14 in `handoff/context/decisions.md`)

**Rule.** All eight settings, the same two segments, the fair protocol of section 7 with tries 1 and 2 first and try 3
only on a split. The two segments are the first two of this priority list (fixed now; it orders work and sets no
difficulty) that pass step 6 (they separate Haiku low and are not topped by it):

| priority | segment | reason |
|---|---|---|
| 1 | GAME X (L9-L12) | directly "harder but not longer"; at most 4 levels |
| 2 | COUNT2 (L1-L12) | the only numeric sub-answers (tolerance and `close` misses: the precision half of the request); its predecessor clustered 6 of 8 settings at L5 (M1) |
| 3 | LOGIC2 | |
| 4 | UNLOCK X | |
| 5 | SPEC2 | predicted not to separate (section 5) |
| 6 | UNLOCK base, GAME base | staged chain2 horizons exist (MEASURED); two base GAME instances carry the period shortcut (M7) |

**Money gate.** Segment by segment; inside a segment the eight settings cheapest first, in parallel. The second segment
starts only if (spent + ESTIMATED timeout charges + the second segment's estimate) <= $200; that estimate is re-made from
the first segment's MEASURED cost. Otherwise it is deferred for all eight. A hard stop at $230 inside a segment marks
the remaining levels `incomplete: budget` (horizons `>= L`). Fable stages also need step 4's plan reading to show the
Fable limit clear; otherwise their calls are `refused (service)` and wait for the reset.

**Cost (ESTIMATED; c from M12, p from M11, ceilings M13).** Per setting and segment: passed levels about 2c per try chain,
tried about 2.2 times (2, plus a tiebreak on about 20 % of passed levels); the break level f = p x ceiling + (1 - p) x c,
tried about 2.3 times.

| setting | c | f | 3 tries: 3 x (2c + f) | 7a: 2.2 x 2c + 2.3 x f |
|---|---|---|---|---|
| Haiku 5.5 low | $0.05 | $0.06 | $0.47 | $0.35 |
| Haiku 5.5 max | $0.12 | $0.17 | $1.22 | $0.91 |
| Sonnet 5.5 medium | $0.80 | $1.46 | $9.18 | $6.87 |
| Opus 5.5 high | $1.20 | $2.88 | $15.84 | $11.90 |
| Sonnet 5.5 max | $1.00 | $2.58 | $13.74 | $10.33 |
| Fable 5.2 high | $3.50 | $5.74 | $38.22 | $28.59 |
| Opus 5.5 max | $1.20 | $3.60 | $18.00 | $13.56 |
| Fable 5.2 max | $2.50 | $6.48 | $34.44 | $25.90 |
| per segment, 8 settings | | | $131.1 | $98.4 |

- Step 7a: 2 segments x $98.4 = about $197 (ESTIMATED, upper side: timed-out tries at the p90 ceiling; with median
  rates about $190). GAME X at the size Haiku low passed should time out less, so it is likely cheaper.
- Calls (ESTIMATED): COUNT2 about 54 levels run over the eight settings (Haiku low h = 3, then 4, 5, 6, 6, 7, 7, 8,
  plus the failed level) x 2.2 = about 119; GAME X about 25 levels x 2.2 = about 55; step 7a about 174 calls. Upper bound
  (no stop, every tiebreak): (12 + 4) levels x 3 x 8 = 384.
- Deferred for all eight settings until the user raises the budget (ESTIMATED with the 7a rule, $98.4 each):

| deferred segment (if GAME X and COUNT2 pass step 6) | ESTIMATED |
|---|---|
| LOGIC2 | $98 |
| UNLOCK X | $98 (likely less: size Haiku low passed) |
| SPEC2 | $98 |
| UNLOCK base | $98 |
| GAME base | $98 |
| total | about $492 |

  If a segment of priority 1-2 fails step 6, the next on the list takes its place and the list of deferred segments
  shifts accordingly.
- What 7a gives up: five segments have no fair horizons in step 7 (UNLOCK and GAME base keep their staged chain2
  horizons); precision is measured on tries 1-2; accuracy cells have about 2.2 tries instead of 3. Horizons are not
  affected (the pass decision equals 2 of 3).
- What a setting skips: every level above its first failed level in a segment (`skipped: stop`); for UNLOCK and GAME a
  stop in L1-L8 never skips L9-L12. Skipped levels are blank in every table and never enter an accuracy mean.

## 13. Relation to step 5 (suite v3 probe)

Step 5 ran as v3-cal-1 (M15). It is a separate suite and sets no tier4 level. It shares the scoring vocabulary: v3 rows
store `checks`, `score` (share of checks passed) and `grade_note`, the same meaning as `score` here; step 9 reports them
with the outcome kinds of 8.1 (a timed-out v3 run is `timeout`, its partial score kept apart). The verdict's finding that
Haiku low's misses were figures wrong to the cent supports keeping accuracy and precision apart (8.4).

## 14. Open problems

1. Budget: the full fair rule over all seven segments is about $918 ESTIMATED with 3 tries ($689 with the 7a tries);
   step 7a runs two segments for about $197 and defers about $492 of segments, waiting for the user.
2. The premise "every setting timed out at L8" holds for GAME (all four that reached it, M6), not UNLOCK (wall L4-L6,
   M5). The X sizes are now placed from Haiku low's last pass for both (6.1).
3. GAME base L7 rep 1 and L8 rep 2 have a period-10 shortcut (M7); they stay (manifest) and are reported apart (8.4).
4. `evaluate.py` climbs each rep on its own (M14); the fair protocol needs the per-level mode of 8.3.
5. INDUCE is not in the third chain, so its chain2 horizons stay on the staged protocol.
6. LOGIC2 may be passed by Haiku low at every size that generates (it solves 9 x 9 LOGIC, M2); its separation must come
   from sigma and the search class; if not, section 9's exit applies. SPEC2 carries the same risk (section 5).
7. COUNT2's work grows about 100x from family L4 to L12 (ESTIMATED); kept (fixed formula, R3), with `work` and generate
   times printed, so the section 9 time-wall case can be applied from counts.

## 15. Step 3 extra builder job: suite v3 re-make (builder E: sonnet/medium)

Source: `calibration/v3-cal-1/VERDICT.md` (M15), `calibration/HANDOFF.md`, `skill/token-budget-runner/EVALUATOR.md`
section "Suite v3", `skill/token-budget-runner/scripts/bench_suite3.py`.

- Re-make definition-audit, bugfix-library and csv-merge-notools under a NEW suite name: a new module
  `skill/token-budget-runner/scripts/bench_suite4.py` with `SUITE = "v4"` and task names `definition-audit-v4`,
  `bugfix-library-v4`, `csv-merge-notools-v4` (spare tasks, as v3's). v3's tasks and hashes stay unchanged.
- Difficulty by SIZE and STRUCTURE only, never wording, following bench_suite3's own rules (every graded behaviour is in
  the task's documents; every seeded bug or rule is shown to matter by the selftest; any correct method passes; reference
  answers worked out two ways):

| task | v3 (MEASURED, HANDOFF) | v4 direction (ESTIMATED sizes, builder fixes them and records them) |
|---|---|---|
| definition-audit | 265 invoice rows, 26 credit notes, 12 rules, 21 known mistakes, 8 figures | about 2.5x rows and credit notes, 4-6 more dictionary rules with planted cases, more known mistakes, the same 8 figures to the cent |
| bugfix-library | 11 seeded bugs (2 visible), 14 checks | about 18 seeded bugs (2 visible), one check per bug plus the visible, regression and intact checks |
| csv-merge-notools | 3 files of 60 rows, 3 region totals | 3 files of about 180 rows with more irregular rows (missing units, padded prices), more regions; totals to the cent |

- Pin the v4 hashes in `skill/token-budget-runner/scripts/selftest_bench3.py` (new pins beside the v3 ones), with the
  same offline checks bench_suite3 has (reference passes, planted traps fail). Rebuild `dist/` (`tools/build_dist.py`)
  and run `selftest.py`, `selftest_bench.py`, `selftest_bench3.py`: 0 failed.
- Probe v3-cal-2 before step 7: Haiku low and Sonnet medium, 3 repeats, the three v4 tasks (18 runs), as two `bench`
  commands with `--run v3-cal-2`, exported to `calibration/v3-cal-2/`. ESTIMATED $2-4 (v3-cal-1: $1.47 MEASURED for 30
  runs; the v4 tasks are larger). Same reading rule: a task passed by both every time, or by neither ever, does not
  separate.
- The two separating no-tools tasks get their level marked MEASURED in EVALUATOR.md and bench_suite3.py (decision of
  2026-12-14, resume 2).

## 16. Review response (EXPANSION-REVIEW.md)

BLOCKERS, all fixed: 1 solver independence (10.1-10.2: prompts, answer/grader paragraphs and a claims sheet only, no
generator methods); 2 departures from BUILD-SPEC 11 stated (2.1) and X sizes placed from Haiku low only (6.1); 4 GAME
prompt bound = longest base prompt 1,790, X3 feasible (6.1, MEASURED 1,758-1,764 at that size); 5 one fixed size per X
level, checked by C10 (identical knobs, work and prompt bounds).

SHOULDs applied: 3 (R3, step 6 manifest and check4, solvers to family 16), 6 (bands moved below the timeout wall via
Haiku low's last pass), 7 (X5+ pre-registered with the 4-settings trigger), 8 (M7, `diag.periodic`, conservative test
stated), 9 (invariant table, layout, sub-seed limit), 10 (a, b: primary key method and head weighting), 11, 12, 13
(priority 5 and risk stated), 14, 15, 16, 17, 18, 19 (segment-level deferral), 20, 21 (sections 13, 15).
Rejected in part (1): 10(c), shrinking COUNT2's work growth now. The table is fixed by formula before any model sees it
(R3), and only step 6's Haiku low calibration places its window; changing the growth on a guess would be the
pre-calibration tuning BUILD-SPEC 11 rules out. The section 9 time-wall case handles it from counts (open problem 7).

NITs applied: 22 (pass on right == Q), 23, 24, 25, 26 (A5), 27, 28 (M5, M6), 29, 30 (M12).
