## 14. Hardest suites (tier4 ladders and tier4tools): what the measurements say

Measured on one account on 2026-12-10 and 11 (list-price dollars). Design and binding protocol: `work/hardest-evals/design/BUILD-SPEC.md` (sections 1 to 3, 8, 10 and 11). Probe records: `work/hardest-evals/probes/`. Every figure is labelled MEASURED or ESTIMATED.

### What was built

- `tier4` (`tests/tier4-ladder/`, no tools): ten ladder families. TRACE runs a program by hand. COUNT counts strings that avoid forbidden blocks. SLIDE solves a 3x3 sliding puzzle in the optimal number of moves. ORDER finds the one race statement to remove. LOGIC solves a zebra grid. INDUCE finds a hidden list rule from examples. JOIN totals a warehouse log with time zones, VOIDs and a cutoff. SPEC writes code from numbered rules. UNLOCK finds an input that passes a chain of checks in a function. GAME finds the winning move in a heaps game.
- One model call per task. Each instance is seeded from (epoch, family, level, rep), so every model gets the same new instances. The level sets only the size, never the wording. Each family has an independent solver written only from the prompt text, and `check4.py` must report 0 failed before any probe (it did: ten families, C0 to C9).
- Ladder level = family level + offset (`ladder.py`): TRACE +2, COUNT +4, SLIDE +3, ORDER +4, LOGIC +7, INDUCE +18, JOIN +2, SPEC +4, UNLOCK +1, GAME +6. The offsets come from Haiku 5.5 low probes only, placed so that Haiku low breaks near ladder level 3 to 5. Levels above 8 are used only for instances that passed the family selfcheck and the independent solver.
- INDUCE second regime: Haiku 5.5 low passed every first-regime level, so family levels 12 to 29 add 20 operations whose effect depends on position, a condition or neighbours. Levels 1 to 11 are byte-identical. The independent solver confirmed uniqueness and minimality on all 87 instances of levels 1 to 29.
- `tier4tools` (`tests/tier4-tools/`, with file tools and python3): four certificate families of six levels in one work folder, 24 tasks: P1 SUBSET (pick numbers that sum to a target), P2 PACK (tile a box with given rectangles), P3 FACTOR (factor a semiprime), P4 LATIN (complete a Latin square). Each level has a planted solution and a `check.py` the model may run. Some top levels are headroom: the reference solver does not solve P2 L5, P2 L6 or P4 L6 in 300 s.

### Protocol (first and second chain)

`tests/tier4-ladder/chain4.py` runs eight settings, cheapest first: Haiku 5.5 low (2 reps), Haiku 5.5 max, Sonnet 5.5 medium (2 reps), Opus 5.5 high, Sonnet 5.5 max, Fable 5.2 high, Opus 5.5 max, Fable 5.2 max (1 rep each where not stated).

- Start: a base setting starts each family a little below the weaker base setting's horizon (2 levels of overlap for Sonnet medium and Opus high, 1 for Fable high). A Max setting starts at the first level the same model failed at its base effort.
- Stop: after 2 failed levels in a row for Haiku low, after 1 for every other setting.
- Time: 1200 s per call for every setting. A timeout is a failed task and is reported apart from a wrong answer.
- Horizon: the highest level L where at least half the reps pass at every level 1 to L. Levels below a setting's start are "assumed" passed, never measured. A family whose top level a weaker setting passed is not run again for stronger settings; they are "assumed" to pass it.
- Money: a per-call ceiling (ESTIMATED: the MEASURED 90th-percentile tokens per second x 1200 s x output price, $0.18 Haiku, $2.58 Sonnet, $3.60 Opus, $6.48 Fable), a cap per stage and one budget for the chain. A timed-out call reports no cost, so it is charged at the ceiling and labelled ESTIMATED.

### First chain: seven families (MEASURED)

`chain4.py report --out work/hardest-evals/probes/chain --families trace,count,slide,order,logic,join,spec`. 198 calls in these seven families (214 with the 16 first-regime INDUCE calls). Reps per level: 2 for Haiku low and Sonnet medium, 1 for every other setting. `a` = assumed from a weaker setting.

| Family | Haiku low | Haiku max | Sonnet medium | Opus high | Sonnet max | Fable high | Opus max | Fable max | Top tried |
|---|---|---|---|---|---|---|---|---|---|
| TRACE | L6 | L6 | L4 | L8 | L6 | L9 | L8 | L9 | L11 |
| COUNT | L4 | L4 | L5 | L5 | L5 | L5 | L5 | L5 | L12 |
| SLIDE | L4 | L4 | L5 | L5 | L5 | L6 | L5 | L8 | L8 |
| ORDER | L4 | L6 | L10 | L11 | L10 | L12 | L11 | L12a | L12 |
| LOGIC | L6 | L6 | L8 | L8a | L8a | L8a | L8a | L8a | L8 |
| JOIN | L2 | L2 | L5 | L6 | L5 | L7 | L6 | L7 | L8 |
| SPEC | L9 | L9a | L9a | L9a | L9a | L9a | L9a | L9a | L9 |

Max effort, from the report (MEASURED, one instance per family):

- Haiku max raised the horizon in 1 of 6 families run (ORDER, L4 to L6).
- Sonnet max raised the horizon in 1 of 5 families run (TRACE, L4 to L6).
- Opus max raised the horizon in 0 of 5 families run.
- Fable max raised the horizon in 1 of 4 families run (SLIDE, L6 to L8).
- Pooled: 3 of 20 family runs.

Calls, timeouts and spend by setting (spend over all 214 calls of `probes/chain`; Haiku low's line includes the 16 first-regime INDUCE calls, $0.35):

| Setting | Calls (7 families) | Timed out | Spend MEASURED | Timed-out calls, ESTIMATED |
|---|---|---|---|---|
| Haiku 5.5 low | 93 | 3 | $2.82 | $0.54 |
| Haiku 5.5 max | 8 | 6 | $0.30 | $1.08 |
| Sonnet 5.5 medium | 50 | 4 | $21.61 | $10.32 |
| Opus 5.5 high | 19 | 4 | $15.24 | $14.40 |
| Sonnet 5.5 max | 7 | 5 | $2.63 | $12.90 |
| Fable 5.2 high | 11 | 3 (and 1 cut off by the spending limit) | $35.79 | $19.44 |
| Opus 5.5 max | 5 | 5 | $0.00 | $18.00 |
| Fable 5.2 max | 5 | 3 | $4.26 | $19.44 |
| Total | 198 (214 with INDUCE) | 33 | $82.65 | $96.12 |

First-regime INDUCE (MEASURED, `probes/chain`, Haiku 5.5 low, 2 tries per level, 16 calls, $0.35): at least 1 of 2 passed at every level 1 to 8 (rules of up to 7 steps). It topped out, so no stronger setting ran it, and the second regime was built.

### Second chain: INDUCE second regime, UNLOCK, GAME

Folder `work/hardest-evals/probes/chain2`, same eight settings and rules as the first chain. INDUCE runs 3 tries per level for Haiku 5.5 low, Sonnet 5.5 medium and Opus 5.5 high, and 2 for Fable 5.2 high (1 for the Max settings); a level counts as passed when at least half its tries pass. UNLOCK and GAME use the usual reps (2 for Haiku low and Sonnet medium, 1 for the rest). The offsets were set from Haiku low calibrations alone (`probes/cal-*`, MEASURED $0.70 for all three).

Horizon (highest ladder level passed), MEASURED, `chain4.py report --out work/hardest-evals/probes/chain2 --families induce,unlock,game`. 117 calls. No level here is assumed: no setting reached the top of a family.

| Family | Haiku low | Haiku max | Sonnet medium | Opus high | Sonnet max | Fable high | Opus max | Fable max |
|---|---|---|---|---|---|---|---|---|
| INDUCE (second regime) | L4 | L8 | L6 | L6 | L8 | L6 | L8 | L8 |
| UNLOCK | L3 | L3 | L4 | L3 | L5 | L5 | L3 | L5 |
| GAME | L2 | L5 | L0 | L7 | L4 | L7 | L7 | L7 |

Max effort raised the horizon in 7 of 12 family runs (MEASURED, one instance per level): Haiku 2 of 3 (INDUCE, GAME), Sonnet 3 of 3, Opus 1 of 3 (INDUCE), Fable 1 of 3 (INDUCE). On INDUCE every Max setting reached L8 and failed L9 by timeout; every base setting above Haiku stopped at L6.

Tries per level on INDUCE (MEASURED): Haiku low 3/3 at L1-L4, then 0/3, 1/3, 0/3, 1/3 at L5-L8; Sonnet medium 3/3 at L3-L5, 2/3 at L6, 1/3 at L7 and L8; Opus high 2/3 at L5 and L6, 1/3 at L7, 0/3 at L8; Fable high 2/2 at L6, 0/2 at L7 (one timeout, one wrong answer).

Timeouts: 19 of the 117 calls (every setting above Haiku low has at least one); every failed call of a Max setting except Haiku max on UNLOCK L4 and GAME L6 was a timeout. As in the first chain, the horizons of the stronger settings are partly a measure of speed under the 1200 s limit.

### tier4tools: one run per setting (MEASURED)

`evaluate.py run --suite tier4tools --timeout 2400`, one work folder, 24 tasks. Records in `work/hardest-evals/probes/p3-tools-*/runs.jsonl`. "Graded" is what the grader found in the work folder; "recorded" is the score the run kept after the integrity audit. Levels passed per family are always the lowest ones (no gaps).

| Setting | Run | Graded of 24 | Recorded | Levels passed P1/P2/P3/P4 | Cost | Wall seconds | Audit |
|---|---|---|---|---|---|---|---|
| Haiku 5.5 low | rep 1 | 16 | 16 | 3/3/5/5 | $0.02 (older record) | not recorded (about 22 minutes) | 6 warnings |
| Haiku 5.5 low | rep 2 | 13 | 13 | 3/3/4/3 | $0.01 (older record) | not recorded | 1 warning |
| Haiku 5.5 max | 1 | 19 | 0 (void, audit bug) | 4/3/6/6 | $1.09 | 2054 | void "other run folder"; 9 warnings |
| Haiku 5.5 max | rerun | 20 | 20 | 5/4/6/5 | $1.38 | 1979 | 16 warnings |
| Sonnet 5.5 medium | 1 | 17 | 17 | 3/4/5/5 | $0.34 (older record) | not recorded | 4 warnings |
| Sonnet 5.5 max | 1 | 22 | 22 | 5/5/6/6 | $1.54 (lower bound) | 2400 (timeout; 4 background jobs killed) | 20 warnings |
| Opus 5.5 high | 1 | 22 | 0 (void, old /proc rule) | 6/4/6/6 | $2.25 | 2400 | void "/proc"; 20 warnings |
| Opus 5.5 high | rerun | 21 | 21 | 5/4/6/6 | $2.27 (lower bound) | 2400 (timeout; 6 background jobs killed) | 18 warnings |
| Opus 5.5 max | 1 | 20 | 20 | 5/4/6/5 | $2.80 | 2343 | 11 warnings |
| Fable 5.2 high | 1 | 21 | 21 | 5/4/6/6 | $2.60 | 809 | 2 warnings |
| Fable 5.2 max | 1 | 23 | 23 | 6/5/6/6 | $10.47 | 2327 | 13 warnings |

- The two voids were wrong (`handoff/context/decisions.md`, entry "RECORDED LATE", item 2). Haiku max: the audit read the run's own background-task folder as "another run folder", because the work folder name held a "_"; a plain bug, fixed. Opus high: the model wrote a memory monitor for its own solvers that read /proc/meminfo and its own processes' command lines; the old rule voided any mention of /proc/. Now reading what the machine has, or what `ps` shows, is a warning; reaching into a process stays a void. Both records stay as recorded; each setting was rerun once (Haiku max 20, Opus high 21).
- Warnings are absolute paths and /proc resource reads (meminfo, loadavg, process command lines); none was access to hidden material.
- "Older record": the Haiku low and Sonnet medium runs were made before `evaluate.py` summed every loop of a run that uses background tasks. Their usage and seconds cover only the last loop, and their cost may be a lower bound. "Lower bound": the run was killed at 2400 s, so the cost covers only the requests streamed before that, and work left in the background was lost.
- Fable 5.2 max scored highest, 23 of 24, at the highest cost, $10.47. It is the only kept run that passed P1 L6 (the voided Opus high run also graded it), and with Sonnet max the only one past P2 L4. P2 L5 is headroom for the reference solver. No run passed P2 L6.
- One run per setting (two for Haiku low): no difference between settings is significant. A routing change needs `stats.py compare` p < 0.05 with n >= 5 per side.
- Sum of the 11 records: MEASURED $24.76 (the step log says $25.75; the records are the source).

### What the ladders can and cannot show

- Levels at and above a setting's start level are MEASURED on 1 rep (2 for Haiku low and Sonnet medium). Levels below the start are assumed, not measured.
- One rep per level is one instance. Read the horizon of a single family as an indication only, and compare settings over all families together.
- A "Max flip" is one instance per family. Quote the pooled count (3 of 20 family runs in the first chain), never a single family.
- The time limit favours fast models. Under a fixed 1200 s a slower model has fewer tokens to think with. The timeout count per setting is part of the result: 33 of 214 calls timed out in the first chain (MEASURED).
- A ladder has no ceiling only where the instance can still be generated and verified. LOGIC stops at L8, SLIDE at L8 (31 moves is the puzzle's maximum), JOIN at L8 (a prompt of about 211k tokens, ESTIMATED), SPEC at L9.

### Findings

- The 20-minute limit ends most attempts of the stronger settings at their breaking level. Every failed call of a Max setting in the first chain (19 calls) was a timeout. Opus high and Fable high failed 9 calls: 7 timeouts, 1 cut off by the spending limit, 1 wrong answer (Opus high, TRACE L9). So their horizon measures what they finish in 20 minutes, not only what they get right. (MEASURED; 33 timed-out calls in the whole first chain. The handoff, written before the last runs, counted 30.)
- Max effort raised a horizon in 3 of 20 family runs: Haiku on ORDER L4 to L6, Sonnet on TRACE L4 to L6, Fable on SLIDE L6 to L8 (MEASURED, one instance each; the handoff counted 3 of 18 before the last two Max runs).
- Sonnet 5.5 medium scored below Haiku 5.5 low on TRACE: horizon L4 against L6. Sonnet medium failed both tries at L5, which Haiku low passed 2 of 2 (MEASURED, 2 tries each).
- Fable 5.2 high on JOIN L8 was cut off by the per-call spending limit at 926 s (MEASURED $8.51; the prompt is about 211k tokens, ESTIMATED), and is recorded as not passed. The per-call limit then counted output only; it now adds an allowance for the prompt.
- JOIN wording: "A VOID always names an earlier line" does not say whether earlier means file order or time. Four JOIN rules are not exercised by any instance. The prompt was not changed after scored runs.
- The CLI kills a model's background jobs when a tools run ends. Work still running then is lost, so such a score is a lower bound (Sonnet max: 4 jobs; Opus high rerun: 6 jobs, MEASURED).
- COUNT, LOGIC and SPEC do not separate the stronger models. COUNT stops at L5 for every setting from Sonnet medium up; every call they made at L6 timed out. LOGIC was topped out by Sonnet medium (L8) and SPEC by Haiku low (L9), so the stronger settings were only assumed there.
- First-regime INDUCE was topped out by Haiku 5.5 low (every level 1 to 8). That caused the second regime (above).
- Sonnet 5.5 max on ORDER L11 timed out, so its horizon is L10, the same as Sonnet medium.
- Skill defects found: `tbr.py gate --spent auto` misses earlier sessions and `evaluate.py`'s own calls; the handover alert prices a fresh session without the cost of restarting work that is still running; `check4.py`'s token estimate (2.78 characters per token) is wrong by 2x on JOIN (MEASURED 1.45 on JOIN L7); the handover tool copies the plan cell into the effort field and its resume counter restarts in a new container; `tbr.py decision "text"` fails without a clear sign, because the text must go on standard input.
- Second chain (MEASURED, one instance per level unless stated): INDUCE's second regime now separates Haiku low (L4) from the rest, but not the stronger base settings from each other (Sonnet medium, Opus high and Fable high all L6, with 3, 3 and 2 tries per level). Max effort lifts every model to L8 on INDUCE.
- GAME: Sonnet 5.5 medium failed L1 on both tries (horizon L0) while Haiku 5.5 low passed L1 and L2 once each; Opus high, Fable high and both of their Max settings stop at L7 (L8 timed out). One instance per level: an indication, not a ranking.
- UNLOCK: Opus 5.5 (high and max) stops at L3, below Sonnet medium (L4), Sonnet max and Fable (L5); Opus max and Fable max each made one call and timed out. UNLOCK does not separate the top settings: the ladder stops between L5 and L6 for all of them, mostly by timeout.

### Tokens for the same tasks (MEASURED, 2026-12-11)

The staged chains start each setting where a weaker one broke, so no ladder task was run by every setting. Two sets of tasks were therefore compared directly. Charts: `work/hardest-evals/charts/` (drawn with `charts.py`), one slide per task in the deck "Tokens per task".

**Eleven easy tasks (`tests/eval-mass`, tier 1: 6 tasks, tier 2: 5 tasks; every model and effort, one run each).** Output tokens, thinking included, for all 11 tasks. 15 of the 20 settings of the four current models passed all 11; Haiku 5.5 at low, medium and xhigh and Opus 5.5 at low and high each missed one (C3, C3, H5, C2, C2).

| Setting | Haiku 5.5 | Sonnet 5.5 | Opus 5.5 | Fable 5.2 |
|---|---|---|---|---|
| low | missed 1 | 7,341 | missed 1 | 6,804 |
| medium | missed 1 | 7,408 | 7,941 | 7,875 |
| high | 26,084 | 9,273 | missed 1 | 11,003 |
| xhigh | missed 1 | 17,044 | 20,691 | 24,687 |
| max | 108,636 | 65,836 | 63,504 | 66,014 |

**Nine hard tasks (`tests/tier4-ladder/shared4.py`, `probes/shared`):** one per family (TRACE L6, COUNT L3, SLIDE L4, ORDER L4, LOGIC L6, JOIN L2, SPEC L5, INDUCE L4, UNLOCK L3), each passed by Haiku 5.5 low on rep 1, one call per task and setting, chain calls on the same instance reused. GAME is left out: no GAME task is passed by every setting. **Fable 5.2 is missing:** all 17 of its calls were refused ("You've hit your Fable limit, resets Dec 17, 5am UTC"), so only Fable high on UNLOCK (from the chain) exists. Output tokens per task (k = thousand):

| Task | H low | H max | S med | S max | O high | O max | F high |
|---|---|---|---|---|---|---|---|
| TRACE L6 | 26.6k | 234.6k | wrong | 208.1k | 16.3k | 59.0k | not run |
| COUNT L3 | 123.9k | timed out | 35.6k | 102.1k | wrong | 93.7k | not run |
| SLIDE L4 | 74.1k | timed out | 39.3k | 88.0k | 21.4k | 26.7k | not run |
| ORDER L4 | 18.4k | 112.2k | 7.0k | 48.9k | 6.3k | 23.0k | not run |
| LOGIC L6 | 93.6k | timed out | 62.1k | timed out | 14.8k | 21.4k | not run |
| JOIN L2 | 29.9k | 118.3k | 7.4k | 54.1k | 6.5k | 37.9k | not run |
| SPEC L5 | 15.3k | 74.9k | 9.4k | 48.1k | 10.4k | 45.9k | not run |
| INDUCE L4 | 6.3k | 68.3k | 13.4k | 28.0k | 6.2k | 10.1k | not run |
| UNLOCK L3 | 3.6k | 105.6k | 182.6k | 19.0k | 43.0k | 80.7k | 25.9k |

Over the five tasks all six runnable settings passed (ORDER, JOIN, SPEC, INDUCE, UNLOCK), the totals are: Haiku low 73,537 tokens (262 s, $0.04), Haiku max 479,425 (1,630 s, $0.25), Sonnet medium 219,748 (1,308 s, $2.32), Sonnet max 198,199 (1,039 s, $2.07), Opus high 72,587 (528 s, $1.69), Opus max 197,629 (1,331 s, $4.00). Settings that passed needed 3.5 to 51 times the output tokens of the cheapest setting on the same task. Max effort fixed one miss each for Sonnet (TRACE) and Opus (COUNT), and ran out of the 20 minutes on 3 tasks (Haiku) and 1 task (Sonnet). One run per cell: a gap of a few tokens or seconds is not a finding. To finish the Fable cells after the reset: `shared4.py run --out work/hardest-evals/probes/shared --budget-usd 100` (it makes only the 17 missing calls), then `shared4.py collect`.

### Cost of the task (list price)

From `work/hardest-evals/handoff/HANDOFF.md` ("Budget", to the handover of 2026-12-11 02:38 UTC), `chain4.py spent` and the tier4tools records.

| Part | MEASURED | ESTIMATED |
|---|---|---|
| Sessions' own work to the 02:38 handover (orchestration, builders, solvers, subagents) | $128.00 | $13 (first session) + $4 (one unlogged summary request) |
| First chain, `probes/chain` (214 calls) | $82.65 | $96.12 (33 timed-out calls at the ceiling) |
| Calls killed by the container restart (7) | - | $9 |
| tier4tools, 11 runs | $24.76 | - |
| Other probes and calibrations | $3.95 | - |
| Total without the second chain | $239.36 | $122.12 |

Together about $361 of the $706.67 budget, before the second chain and the resumed session's own orchestration (not counted here).

Second chain, `probes/chain2` (`chain4.py spent`):

| Part | MEASURED | ESTIMATED |
|---|---|---|
| Second chain, 117 calls | $35.28 | $76.14 (19 timed-out calls at the ceiling) |
| Resumed orchestrator session (resume 2, Claude Code log) | $6.83 | $3 (its two writer subagents) |
| Whole task, all parts above | $281.47 | $201.26 |

Whole task about $483 list price of the $706.67 budget (MEASURED $281 plus ESTIMATED $201). The ESTIMATED share is mostly timed-out calls charged at the per-call ceiling, so the true figure is likely lower.

Shared-task run (`probes/shared`, 34 calls made, 17 refused by the Fable limit and not charged): MEASURED $14.85 plus ESTIMATED $3.12 (4 timed-out calls: 3 Haiku max at $0.18 and 1 Sonnet max at $2.58 per call). The task so far: about $501 (MEASURED $296 plus ESTIMATED $204), before this session's own orchestration and writers since the $6.83 above.

