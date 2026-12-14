# Eval expansion: independent review of EXPANSION-SPEC.md (step 2 review)

Repo root `/home/user/Token-Evaluator-`, branch `claude/eager-brahmagupta-eafxl0`. Written 2026-12-14 by the reviewer
(opus/high subagent, not the spec's author). Nothing in the spec was edited; nothing was committed.

Read: `work/eval-expansion/design/EXPANSION-SPEC.md` (all 14 sections); `work/hardest-evals/design/BUILD-SPEC.md`
sections 1, 2, 3, 5, 6, 7, 10, 11; `work/hardest-evals/handoff/HANDOFF.md`; `work/eval-expansion/handoff/PLAN.md`,
`BUDGET.json`, `context/decisions.md`, `LEDGER.md`; `calibration/v3-cal-1/VERDICT.md` and `summary.md`;
`tests/tier4-ladder/ladder.py`, `grade4.py`, `chain4.py`, the docstrings and generators of `fam_count.py`, `fam_spec.py`,
`fam_unlock.py`, `fam_game.py`, the solver function lists in `verify/`; `evaluate.py` `do_ladder_run`, `_sum_calls`,
`_load_call`, `_ID_RE`.

Labels: **MEASURED** = from a file here or from an offline computation that ran during this review (command given);
**ESTIMATED** = a calculation on guessed inputs.

Offline checks run for this review (all MEASURED, no model calls):
- `chain4.py report --out work/hardest-evals/probes/chain2`: horizons of M5 and M6 confirmed; note opus-max (start
  UNLOCK L4, GAME L8) and fable-max (start UNLOCK L6, GAME L8) have levels below their start ASSUMED, not run.
- All 331 call files of `probes/chain` (214) and `probes/chain2` (117): timeouts 33 and 19 (M11 confirmed); M12 means
  confirmed (Fable high $2.671 excludes the $8.51 JOIN L8 budget cut-off; with it $3.06).
- Passed calls slower than 600 s: 26 of 216 passes (Haiku max 7 of 9, Fable high 6 of 13, Sonnet medium 5, Opus high
  3, Haiku low 3, Sonnet max 2); slower than 900 s: 10.
- UNLOCK `meta["T"]` and GAME work W (sum of legal moves for n = 0 .. largest heap) per ladder level, seeds 1-3: M9 and
  M10 confirmed. UNLOCK L3 T = 1,905-3,090.
- Full prompt length, max over seeds 1-3 per ladder level: UNLOCK 1,251 / 1,451 / 1,647 / 1,960 / 2,136 / 2,228 / 2,314
  / 2,471 (L1-L8); GAME 1,755 / 1,764 / 1,764 / 1,773 / 1,770 / 1,790 / 1,790 / 1,680 (L1-L8). The GAME sentence "If no
  action is allowed on a heap (here: ...)" is 118 characters and is printed whenever 1 is not in the take set.
- Grundy sequences (`fam_game._table`, takes + unequal splits): GAME ladder L7 rep 1 AND L8 rep 2 have take set {1, 2, 8},
  pure period 10 from n = 1. Of the 84 three-element take sets from 1..9, 12 are purely periodic within N = 100, 150 and
  190 ({1,2,t} and {2,3,t} for t = 5..9 with period 4 or 10, {2,4,7} period 8 from 37, {2,8,9} period 13 from 39);
  none is arithmetic-periodic (g(n+p) = g(n) + s, s != 0, p0 <= N/2, three periods seen).

Verdict: the spec is a strong design (facts sourced, fairness rule mostly sound, scoring cleanly kept apart from speed),
but it has **4 BLOCKERS**, **17 SHOULD** and **9 NIT** findings below, and its step-7 plan does not fit the budget. A fair
variant that runs all eight settings for about $197 ESTIMATED is in the last section.

## Findings

### A. Consistency with BUILD-SPEC sections 10 and 11

**1. BLOCKER — section 10 (solver rule).** The spec says "Solver rule (BUILD-SPEC 5, unchanged)" and then widens the
solver's sources to "prompts ... and sections 3-6 of this file". Sections 3-6 hold the generators' own Key and Build
methods. BUILD-SPEC 5 says solvers are written ONLY from the prompts. The `verify_count2.py` row even prescribes the
generator's method: "its own transfer matrix over (last Lmax-1 letters) and Burnside with periodic words". That is
section 3's Key. Brute force covers k^n <= 2,000,000 only, which is family levels 1-5 (3^12 = 531,441; level 6 has
3^14 = 4,782,969). So from level 6 up, the solver and the generator would share any conceptual error, for example a
wrong start weighting in LINE (finding 10) or a wrong RING(d) for d < o. The check would then not be independent.
**Fix:** each solver subagent gets only (a) the exported prompts and (b) a short "claims to confirm" sheet. The sheet
holds the exact definitions of what must be checked but is not stated in the prompt: uniqueness; the GAME aperiodicity
test and decoy misreadings m1-m3; UNLOCK near-unlock; the LOGIC2 search classes g0/g1/g2. It never holds the Key, Build or
Two-way paragraphs. Delete the method column's prescriptions in section 10 ("its own transfer matrix ...", "its own CSP
with cell branching") and write "a method of its own choosing, stated in its docstring". Keep "never opens any fam_*.py".
Correct the heading to say the rule is BUILD-SPEC 5 plus the claims sheet.

**2. BLOCKER — section 2 R2, section 6.1, section 9: departures from BUILD-SPEC 11 that the spec does not state.**
BUILD-SPEC 11 binds: "difficulty set by size only"; "the ladder window placed from the Haiku 5.5 low probe only";
"nothing tuned on a stronger model's answers". The spec departs from this in four places and labels none of them an
amendment:
 (a) R2 says "SIZE and STRUCTURE", and the X segments raise difficulty by instance-selection constraints at fixed size.
 (b) The 6.1 X work bands are anchored on stronger settings' passes and timeouts: "the last levels any setting above
 Haiku passed" and "L6 being the last aperiodic level passed" are Opus high, Fable high and Sonnet max results from
 chain2. That places a window from stronger models' results.
 (c) Section 9 sizes the headroom (8 levels) from M4-M6, the best settings' horizons.
 (d) The section 9 post-step-7 resize (topped, clustered, time wall) is decided from the eight settings' horizons.
(a), (c) and (d) are defensible: they use counts, never answer content, and are pre-registered. But a binding rule
cannot be changed silently, and builder D needs the band before it starts.
**Fix:** add a paragraph "Amendments to BUILD-SPEC 11" that lists (a)-(d), each with the user's words it serves. Record
it with `tbr.py decision`. For (b), either keep it as an explicit amendment ("pass/timeout counts of earlier chains
only, never answer content"), or re-anchor on Haiku low only, which finding 6 recommends for cost reasons too: UNLOCK X
at Haiku low's last passed base level L3 (T 1,905-3,090), GAME X at Haiku low's break level L3 (W 849-1,388). With the
second option, section 9 pre-registers X5+ for the case that most settings top X4 (finding 7).

**3. SHOULD — sections 3, 4, 5 ("Level table ... ESTIMATED until step 6"), section 9, section 11.** BUILD-SPEC 11
requires "the level table fixed by formula before any model sees it". "ESTIMATED until step 6" reads as if step 6 may
reshape the tables. Section 9 shows step 6 only sets OFFSET (or extends by formula). Two consequences are not written
down. First, the manifest written in step 3 (OFFSET placeholder 0) changes for `count2`, `logic2` and `spec2` once step 6
sets the offsets, and BUILD-SPEC 7.2 requires "Rebuild the manifest, rerun check4" then. Second, the step-3 solver checks
cover family levels 1-12, but after an offset of e.g. 4, ladder L9-L12 are family 13-16, first seen by `preverify` in
step 6.
**Fix:** write "level table FIXED by this formula; only OFFSET is set in step 6". Add to step 6: `manifest --write`
(old items unchanged) and `check4.py` 0 failed after the offsets are set. Run the step-3 solvers on family levels 1-16
(the largest plausible offset + 12), so that a wording finding surfaces in step 3, not after calibration.

### B. The new generators (precision, uniqueness, shortcuts)

**4. BLOCKER — sections 6.1 and 6.2 (GAME X prompt bound is infeasible at X3).** The bound "full prompt <= 1,680" is
the ladder L8 maximum. L8 happens to be the SHORTEST per-level maximum of the base ladder (L2-L7 maxima are 1,764-1,790,
MEASURED above), because its rep-1 and rep-3 take sets contain 1. X3 requires a take set without 1, which prints the
118-character no-move sentence. GAME L5 rep 2 (7 heaps, that sentence present) is 1,770 characters, and dropping two
heaps saves only about 20. So no X3 or X4 position with 5 to 8 heaps meets 1,680: by R1 the X table ends at X2. At
X1-X2 the bound silently forces take sets that contain 1. That skews the draw toward {1,2,t}, exactly the family that
is periodic (5 of the 12 periodic sets).
**Fix:** bound = the longest base prompt, max over ladder L1-L8 and seeds 1-3: GAME 1,790, UNLOCK 2,471. Word it as "not
longer than the longest base prompt". Correct M8 and the 6.1 table.

**5. BLOCKER — sections 6.1, 6.2, 6.3 (X size is not pinned, and the size choice is underspecified).** Every X level may
draw its size anywhere in a band. For GAME: "N chosen so that work(key) lies in the band", with W from 2,044 to 8,535,
a factor of 4.2, and 5-8 heaps. For UNLOCK: "(v, R, k) chosen deterministically from the candidates ... so that T lies
in the band", with T a factor of 2.2 and D ranging from 15^4 = 50,625 to 10^6. So X4 may be four times the work of X1,
and the rise from X1 to X4 can come from size, which is what the user ruled out ("harder but not longer"). C10 checks
only that each level is inside the band. "Deterministically" also gives no order, so a sonnet/medium builder must guess.
**Fix:** per seed, one size for all X levels of a family. GAME: a fixed N_X and a fixed heap count per seed, with
W(X_i) within +-10 % of a fixed target W* (one W* per family, e.g. the band's geometric middle). UNLOCK: one (v, R, k)
for all X levels (the first candidate in the listed order for which X1-X4 all generate within R1), with T(X_i) within
[0.8, 1.25] x T*. C10 adds, per seed: work(X_i) <= 1.25 x work(X1), and prompt chars of X_i <= prompt chars of X1
+ 150 (room for the per-level structure sentences R3 allows).

**6. SHOULD — sections 6.1 and 6.3 (the bands sit where settings timed out).** The premise in 6.1 is "the X levels are
harder by structure at a work size that settings finished". The MEASURED chain2 records say otherwise.
- UNLOCK band T 19,725-42,520 (L4-L5). Opus high and Opus max timed out at L4 (T 19,725-24,425, the band's lower
  edge). Sonnet medium timed out at L5. Fable high passed L5 in 1,022 of 1,200 s. Sonnet max passed L5 (299 s) and
  timed out at L6.
- GAME band W 2,044-8,535 (L4-L6). Sonnet max timed out at L5. Haiku max passed L5 in 1,153 s. Fable high, Opus max
  and Fable max never ran L4-L6 (they started at L7 or L8), so "finished" is unmeasured for 3 of 8 settings.
With harder structure on top, most settings will reach X0 by TIMEOUT. That measures speed, which the user asked not to
measure only, and it costs a ceiling per try (the main budget driver, section E). **Fix:** move the bands down (see
finding 2 for the Haiku-low-only option): UNLOCK X at L3 work (T about 1,900-3,100), GAME X at L4 work (W about
2,000-2,400) or L3. Section 9 already adds structure steps if X is topped, never length.

**7. SHOULD — section 6.2 (GAME X steps target misreadings, not reasoning).** X2-X4 add decoys under misread rules,
a split as the winning move, and distinct heap values. A setting that builds the Grundy table correctly is not slowed
by any of them. A setting that cannot build it in time fails X1 already. Predicted X horizons are bimodal (X0 by
timeout, or X4), which would miss section 9's 3-distinct-values target. **Fix:** pre-register X5+ now, before any
model runs, with a trigger "4 or more settings pass X4", not only "Haiku low passes X1-X4". Prefer steps that raise the
reasoning at fixed W*. Examples: the winning split must have both parts above N/4, so roughly N/4 split candidates per
heap must be checked; or more heaps inside the prompt bound, so the xor combination and the move search grow with W
fixed. State in 6.2 that the decoys measure rule fidelity, not depth.

**8. SHOULD — section 1 M7, section 14 item 3 (shortcut fact incomplete).** "L8 rep 1 ... has no period. So the fast
L7 passes probably used a shortcut that L6 and L8 do not offer" is wrong for L8 rep 2. Family 14, seed 2 has take set
{1, 2, 8}, period 10 from n = 1 (MEASURED above). The fair protocol runs reps 1-3 at every base level, so GAME base L7
(rep 1) and L8 (rep 2) both carry the shortcut. **Fix:** correct M7 and item 14.3. Add `diag.periodic` to every GAME
record so the report can show those two instances apart. Give the base re-run the lowest priority (budget variant).
Also state that the X1 test as written (any p0 + 2p <= N + 1) is deliberately conservative. At N = 100-190 it rejects
2-6 more of the 84 take sets than a "three repeats, p0 <= N/2" test does, through chance matches at the tail, and it
catches all 12 periodic sets. No arithmetic-periodic set exists in this rule family (MEASURED).

**9. SHOULD — section 6.3 (UNLOCK X versus the base generator's invariants).** `fam_unlock.py` makes front gates
stricter towards the end (the last passes 1/10-1/25). It keeps every gate between 1/40 and 1/2 and caps front survivors
at NCAP = 30,000. It asserts that a forward solver succeeds with chance <= 1/4. It allows 1 to 3 passing inputs. Its
`_layout` gives final blocks = k - min(k - ceil(k/3), v - 1), which for (6, 9, 9) is 4 < ceil(9/2) = 5. X3 ("every front
gate passes at least 1/3") contradicts the first invariant. "EXACTLY ONE" replaces the last. The others are not
mentioned. **Fix:** list for the X regime which base invariants hold, which are replaced, and by what. Give the layout
formula (front blocks = min(k - ceil(k/2), v - 1)) and the retry rule (sub-seeds, at most M tries, else R1). Use the
candidate order of finding 5.

**10. SHOULD — section 3 (COUNT2: key cost, start weighting, work growth).**
 (a) Cost. The primary RING method is "trace of M^d" over the de Bruijn graph. At k = 5, o = 4 that is 625 nodes x up
 to 25 quota states x n = 20 steps x 5 letters per start, times 625 starts: about 1e9 steps (ESTIMATED). That is far
 over R1's 60 s in stdlib Python, and over C13's 60 s for the solver. Selfcheck method (3) (fix the head, run the
 Aho-Corasick DP, join tail and head) is about 625 x 16 x ~40 x 25 x 5, about 5e7 (ESTIMATED).
 (b) Start weighting. LINE says "walks ... from any start node", but the start node's own letters count toward qA and
 qB. Without that the quota coefficient is wrong. Brute force catches it only up to family level 5.
 (c) Work growth. COUNT2's work grows about 100x from L4 to L12 (ESTIMATED from the table), with exact integers up to
 about 1e10. That is the time wall M1 diagnosed for COUNT.
**Fix:** make method (3) the primary key, and use the de Bruijn trace as the cross-check only where k^(Lmax-1) <= 256.
State the start-vector weighting. Have builder A print `work` and generate time per level (MEASURED) in the docstring,
so step 6 and the section 9 "time wall" case can tell size from structure.

**11. SHOULD — section 4 (LOGIC2: pinning shortcuts, g2 feasibility, open parameters).**
 (a) Pinning. S with s in {2, 3, 2n-1, 2n} and A with d >= n-1 pin houses, which makes them equal to `X is in house k`
 (forbidden from L3). E and I clauses may also contain `X is in house k`.
 (b) g2 feasibility. Minimal puzzles that defeat repeated failed-literal probing (g1) may be rare at 8x8-10x10. If 40
 tries fail, R1 ends the table at L6, before the levels that matter.
 (c) Open parameters. Unspecified: the class weights, the ranges of d, s and c, and which base forms may appear inside
 E and I.
**Fix:** exclude those s and d values. Count `is in house` inside E and I against the last column. Have builder B
measure the g2 share at 7x7 and 8x8 offline in step 3, and pre-register a fallback before freezing (e.g. "g1 with at
least r probing rounds"). Give the ranges and the base forms.

**12. SHOULD — section 5 (SPEC2 semantics a model and a builder must guess).**
 (a) Repeat placement. Are rules a..b also applied in normal order? Coverage "runs 0 rounds" implies they are not. Say
 "rules a to b are applied only by the repeat, at the position of rule a". Say the same for where group statements stand.
 (b) Control rules. The base SPEC control rules `skip the next j rules` and `stop` (`fam_spec.py`, from family level 5)
 are undefined inside groups and repeats. Exclude them from SPEC2, or define skip as counting positions inside the body.
 (c) The "nesting" column. Values 1-3 are undefined: L1 has no group or repeat yet nesting 1, and depth 3 needs a
 structure the text forbids.
 (d) "last digit of qty" for a negative qty.
 (e) "keep it once (first occurrence)": relative to the old list or to the new one?
 (f) Whether the counter persists across repeat rounds.

**13. SHOULD — section 5 (SPEC2 is predicted not to separate).** Every new class maps to one Python construct: if/elif,
a capped for loop with break, a list comprehension, a copy taken at entry, a local integer. The answer is code, so the
"state not written down" is written down by the program. SPEC, in the same form, was passed by Haiku low at 1,342 rules
(M3). **Fix:** nothing blocks the build. Put SPEC2 last in step-7 priority (budget variant) and keep section 9's exit
("does not separate Haiku low" leads to leaving it out). If a redesign is wanted, use a class that code cannot mirror
line by line (e.g. rules listed out of execution order with "applies after rule j" links), as a new version.

### C. Scoring and the record schema

**14. SHOULD — section 8.2 (fields the spec itself relies on are missing).**
 (a) Reuse fields. Section 7's reuse rule matches on "timeout and prompt sha256", but 8.2 has neither. The chain2 call
 files hold none of them either (MEASURED: e.g.
 `probes/chain2/fable-high/unlock/answers/tier4-claude-fable-5-2-high-1/calls/unlock-L3.json` has no prompt hash, no
 timeout, no epoch).
 (b) Answers for agreement. 8.4 "agreement = sub-answers given identically by all three tries (right or wrong)" needs
 the given answers, but `sub` stores only right/wrong.
**Fix:** add `prompt_sha256`, `timeout_s`, `epoch`, `max_usd`, `try` (1-3), `tiebreak` (bool), `parsed` (the model's own
normalised sub-answers, never the key), and `attempt` / `refused_at` for service refusals. For chain2 reuse, say that the
prompt hash comes from the manifest (C0 proves L1-L8 unchanged) and the timeout from chain2's command line in
`chain.log` (1,200 s).

**15. SHOULD — section 8.2 (`cost_usd` holding the ceiling breaks the money books).** `evaluate._sum_calls` sums every
non-null `cost_usd` as MEASURED and counts nulls in `cost_unknown_calls`. `chain4.spent` charges those at the ceiling
as ESTIMATED. If a timed-out call stores the ceiling in `cost_usd`, the estimate turns into MEASURED and the unknown
count disappears. **Fix:** `cost_usd` stays null on a timeout. Add `cost_ceiling_usd` and keep `cost_estimated`.

**16. SHOULD — sections 7 and 8.3 (service refusals are never retried).** `evaluate._load_call` reuses any reply plus
`calls/<id>.json` on disk, so a recorded service refusal would be "finished" on resume. **Fix:** write refusals to
`calls/<id>.refused-<n>.json`, never the reply file, and say that resume re-calls them.

**17. SHOULD — section 8.3 (a second id regex).** `evaluate.py` line 1584 has its own `_ID_RE = ^([a-z]+)-L(\d+)$`
(used by `summarize`), so `count2-L3` would be dropped silently. Both `horizon_of` copies also start at L1, so a
per-level folder of an X segment gives horizon 0. **Fix:** add `_ID_RE` to 8.3. State that X and fair horizons come
from `chain4.py report` only, never from `ladder.horizon_rows` or `summarize`.

**18. SHOULD — sections 10 and 11 (manifest and EXT).** `ladder.manifest_items` covers LEVELS = 8 per family. The
ladder L9-L12 that step 7 runs (the X segments and the new families) are therefore not hash-frozen. `chain4.EXT` still
lists unlock [9] and game [12], which the new XBASE mapping silently redirects to X levels in staged mode. **Fix:** the
manifest covers every level step 7 can run (to 12) for the new families and the X levels, as additions only. Remove
unlock and game from EXT, or state that staged mode never runs them again. `preverify` must also call the new solver
functions (`near_unlocks`, `period_free`, `decoys`, the LOGIC2 search class); `chain4.verify` only knows the
`count_solutions` and `check_guarantee` hooks.

### D. Fairness

What holds (no finding): same instances (try t = rep t), same 1,200 s, same cap rule, same start (L1 / L9), the same
stop rule for every setting (replacing BUILD-SPEC 10's 2-versus-1, stated), and horizon = 2 of 3, which agrees with
`horizon_of` (2k >= n) for n = 3. Restarting the stop rule at L9 is the same for all. The stop rule never changes a
horizon (the horizon ends at the first failed level anyway); it only limits what accuracy and precision see.

**19. SHOULD — sections 7 and 12 (the budget stop removes the strongest settings).** Deferral per (setting, family,
segment) in cheapest-first order means the four strongest settings are the ones deferred (section 12's own outcome).
"Separations for every model" is then unmet, and what is missing is correlated with strength. Also, "room for 3 x
ceiling x (levels left, at most 2)" cannot keep a 12-level segment from being half-run. **Fix:** defer at SEGMENT
granularity for all eight settings together. A segment, once started, runs for all eight. A hard ceiling hit inside a
segment marks the remaining levels `incomplete: budget`, with horizons printed `>= L` (budget variant, rule 3).

**20. SHOULD — section 8.4 (accuracy figures that cannot be compared).**
 (a) "Accuracy (all)" averages over a different set of levels per setting (the stop rule), so it is mostly a function
 of the horizon.
 (b) "Accuracy (common levels)" is confined to the weakest setting's range.
 (c) "Accuracy (answered)" is conditional on finishing in time, which is selection by speed.
**Fix:** label (a) "not comparable across settings". Add a pairwise "accuracy on the levels both settings ran". Print
the answered n beside (c) and name it conditional.

### E. Step 5 and budget text

**21. SHOULD — section 13 (overtaken by the step-5 verdict).** `calibration/v3-cal-1/VERDICT.md` (MEASURED,
2026-12-14) re-makes definition-audit, bugfix-library and csv-merge-notools under a new suite name. That work belongs to
step 3, followed by a v3-cal-2 probe before step 7 (`context/decisions.md`, resume 2). The spec says step 5 "needs
nothing from step 3". Section 11 has no builder for the re-make and section 12 no cost. **Fix:** add a short section,
or a separate brief, covering:
- the re-make rule: more rows, more rules or more seeded bugs, never wording;
- the builder, and re-pinned hashes in `selftest_bench3.py`;
- the v3-cal-2 cost (about $1.50, MEASURED analog: v3-cal-1 cost $1.47);
- that v3 rows report with the outcome kinds of 8.1. VERDICT's finding that Haiku low's misses were precision misses
  (figures to the cent) supports the 8.4 split of accuracy and precision.

### NITs

**22. NIT — 8.1 / C11.** "Rounded to 4 decimals" and "a multiple of 1/Q" conflict (1/3 is 0.3333). Define pass as
`right == Q`, computed before rounding.

**23. NIT — 8.1.** An `output-limit` call with score 1.0 counts toward "level passed" (section 7) but is left out of
"accuracy (answered)". Say both.

**24. NIT — section 7, per-call cap.** "By construction it binds only after the time limit" is ESTIMATED (p90 rate x
1.5). Fable's JOIN L8 call was cut off by the limit at 926 s before the prompt allowance existed. Write "expected to bind".

**25. NIT — 6.2 decoys.** A decoy under mi should be a move legal under both the real rules and mi (an m1 reader never
proposes a split). Give the `wrong_kind` tie order when a move is a decoy under several readings (m1, then m2, then m3).

**26. NIT — section 8.** BUILD-SPEC 1 says "no partial credit". Say the pass/fail decision still uses score 1.0 and that
partial scores are reporting only.

**27. NIT — section 7.** Fix the calls in flight per setting (e.g. 3) and record `parallel`, so throughput conditions
are the same for every setting.

**28. NIT — M5 and M6.** The Opus max and Fable max horizons rest on ASSUMED levels below their start (UNLOCK L4 / L6,
GAME L8). Mark them so.

**29. NIT — section 3.** COUNT2 open points: the formula above level 12 ("rounded up to a number with >= 4 divisors";
which number?); the redraw policy when the counts are not pairwise different; NECKLACE >= 2 is already implied by "every
count >= 2".

**30. NIT — M12.** Say that the Fable high mean excludes the $8.51 budget cut-off call.

## Budget variant for step 7 (the most important part)

### Facts

- Budget $418.94 (`BUDGET.json`); plan total $377.05 with step 7 at $200 and step 8 (Fable shared runs) at $100,
  which is separate (`PLAN.md`).
- Spent so far: step 1 $2.92, step 5 $1.47 (MEASURED, `LEDGER.md`), step 2 with this review about $15 (ESTIMATED).
- Still owed besides step 7: step 3 $25, step 6 $4, step 8 $100, step 9 $15, v3 re-make and v3-cal-2 about $5
  (ESTIMATED).
- So the most step 7 can have without asking the user is about $418.94 - $19 - $150 = **$249 (ESTIMATED)**, and that
  uses the whole 10 % reserve.
- The spec's own estimate is $918 (ESTIMATED; its arithmetic re-done here and correct: $131.1 per segment for the eight
  settings x 7 segments). The driver is the failed level of the expensive settings. A timed-out try is charged at the
  ceiling (Fable $6.48, Opus $3.60, Sonnet $2.58), and 3 tries at every break level x 7 segments x 6 non-Haiku settings
  is where the money goes.

### Options weighed

| option | saving (ESTIMATED) | fairness | separation cost | verdict |
|---|---|---|---|---|
| lower the timeout (e.g. 600 s) | about 35 % | same for all, but BUILD-SPEC 11 forbids "a shorter time limit", and the user asked for "accuracy and precision, not just speed" | 26 of 216 MEASURED passes took > 600 s, 6 of 13 of Fable high's: they would turn into failures | rejected |
| coarser levels (every other level) | about 14 % per segment (passed levels only; the break level, the dear part, stays) | fair | halves the horizon resolution; endangers the 3-distinct-values target | rejected |
| common calibrated start (e.g. L3 for all) | < 5 % (cost about doubles per level, so L1-L2 are cheap) | brings back "assumed" levels, which the request ruled out; MEASURED counter-case: Sonnet medium failed GAME L1 0/2 while Haiku low passed 1/2 | loses the low-level failures | rejected |
| stop after the first 0-of-3 level | negative (runs more levels) | fair | none | rejected |
| **2 tries, third only on a split** | about 25 % of every segment | fair: same for all, and the level decision is IDENTICAL to "2 of 3" (two agreeing tries cannot be overturned by the third) | precision measured on 2 tries instead of 3 | **adopted** |
| **fewer segments in step 7, deferred for all eight together** | proportional | fair (every setting has the same segments) | the deferred segments wait for more budget | **adopted** |

### The variant (step 7a, all 8 settings, ESTIMATED $197)

1. **Tries.** At every level, tries 1 and 2 run in parallel (reps 1 and 2). Try 3 (rep 3) runs only if exactly one of
   them passed. Level passed = 2 passes, exactly as section 7. Same for every setting. Section 7's "all three always
   run" becomes "the third runs when the first two disagree". The horizon of every setting is unchanged for every
   possible outcome. Precision (8.4 spread and agreement) is computed on tries 1-2 at every level, so it is comparable
   across levels and settings; the tiebreak try feeds only the pass decision and accuracy. Implementation: chain4
   calls evaluate.py with `--reps 2`, then `--reps 3` on a split. The resume rule reuses reps 1-2.
2. **Segments.** Two segments, run by all eight settings. They are picked by a rule fixed now, before any model sees a
   new level. Take the segments that pass step 6 (they separate Haiku low and are not topped by it), in this priority
   order, and run the first two:
   1. GAME X: at most 4 levels; work where Opus high finished L6 in 610 s; directly the user's "harder but not longer".
   2. COUNT2: the only family with numeric sub-answers, so tolerance and `close` misses, the precision half of the
      request; its predecessor clustered 6 of 8 settings at L5 (M1), so it is the clearest test of the INDUCE treatment.
   3. LOGIC2.
   4. UNLOCK X: its band sits on MEASURED timeouts of 3 settings unless finding 6 is applied.
   5. SPEC2: predicted not to separate (finding 13).
   6. UNLOCK base and GAME base: staged chain2 results already exist (MEASURED), and two base GAME instances carry the
      period shortcut (finding 8).
   The priority uses no stronger model's answers. It orders the work and does not set difficulty.
3. **Money gate, fair by construction.** Segment by segment; inside a segment the eight settings run cheapest first, in
   parallel as section 7.
   - The second segment starts only if (spent + ESTIMATED timeout charges + $98) <= $200. If not, it is deferred for
     ALL eight settings, and nothing is half-run across settings.
   - A hard stop at $230 inside a segment marks the remaining levels `incomplete: budget` (horizon printed `>= L`).
   - The $98 per segment is re-estimated from segment 1's MEASURED cost before the gate.
4. **Everything else is section 7 unchanged:** 1,200 s, the cap rule, start at L1 (L9 for X), stop after the first
   failed level, outcome kinds, reuse.

### Cost arithmetic (ESTIMATED; c, p and ceilings as spec section 12, M11-M13)

Per setting and segment, with the variant: passed levels cost about 2c per try chain (cost doubles per level), tried
about 2.2 times (2, plus a tiebreak on about 20 % of passed levels). The break level costs f, tried about 2.3 times
(tiebreaks are commoner there). f = p x ceiling + (1 - p) x c.

| setting | c | f | spec (3 tries): 3 x (2c + f) | variant: 2.2 x 2c + 2.3 x f |
|---|---|---|---|---|
| Haiku 5.5 low | $0.05 | $0.06 | $0.47 | $0.35 |
| Haiku 5.5 max | $0.12 | $0.17 | $1.22 | $0.91 |
| Sonnet 5.5 medium | $0.80 | $1.46 | $9.17 | $6.87 |
| Opus 5.5 high | $1.20 | $2.88 | $15.84 | $11.90 |
| Sonnet 5.5 max | $1.00 | $2.58 | $13.74 | $10.33 |
| Fable 5.2 high | $3.50 | $5.74 | $38.20 | $28.59 |
| Opus 5.5 max | $1.20 | $3.60 | $18.00 | $13.56 |
| Fable 5.2 max | $2.50 | $6.48 | $34.44 | $25.90 |
| **per segment, 8 settings** | | | **$131.1** | **$98.4** |

- **Step 7a = 2 segments x $98.4 = $197 (ESTIMATED).** This is an upper-side estimate: timed-out tries are charged at
  the p90 ceiling. With median token rates (Haiku 256, Sonnet 166, Opus 142, Fable 130 tokens/s, MEASURED in
  `chain4.py`) the ceilings are $0.15 / $1.99 / $3.41 / $6.24, giving $94.8 per segment and $190 for two.
- Margin: $200 - $197 = $3 against the cap. The $230 hard stop is covered by the $249 reachable.
- If finding 6 is applied (bands below the timeout wall), p falls for the X segment and its cost drops further.

### What the variant gives up

- **Five of seven segments are deferred** for all eight settings. They have no fair horizons in step 7a: LOGIC2, SPEC2,
  UNLOCK X, UNLOCK base, GAME base (the last two keep their staged chain2 horizons). Cross-family comparison of settings
  (BUILD-SPEC 10: "compare settings over all families together") rests on 2 fair segments plus the staged chains.
- **Precision** (spread, agreement) is measured on 2 tries per level instead of 3. Accuracy cells have about 2.2 tries
  instead of 3, so intervals are about 1.2x wider.
- **Horizons:** nothing is given up; the pass decision is identical.
- **Wall-clock:** a split level takes two rounds of calls instead of one.

### If all segments are wanted (smallest budgets, ESTIMATED, same arithmetic)

| scope, all 8 settings, fair | spec rule (3 tries) | variant tries |
|---|---|---|
| 2 segments | $262 | **$197** |
| 3 segments | $393 | $295 |
| 5 new segments (base re-runs deferred) | $656 | $492 |
| all 7 segments | $918 | $689 |

No fair variant runs all eight settings on all seven segments within $200. The smallest budget for that is about
**$689**, or **$492** for the five new segments only. Within the $249 that can be reached without asking the user,
the most is two segments. A third needs about $50-100 more from the user. Lowering the time limit would fit more, but
it is excluded by BUILD-SPEC 11 and by the request.
