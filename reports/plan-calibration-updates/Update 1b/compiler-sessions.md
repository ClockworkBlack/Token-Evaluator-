# What the Compiler sessions taught (5–8 Dec 2026)

The token-budget-runner skill ran the Compiler repository's large research merge: a chain of about 27 handover sessions, hundreds of Opus and Sonnet agents, on four plans in turn (per-plan figures: [calibration-by-plan.md](calibration-by-plan.md)). This page keeps only what is new to Token-Evaluator. Sources are on Compiler branch `ccr-c51c927a-rdkhdg-merge` unless named, under `handoff/2026-12-06-merge/` (abbreviated `M/`), and `handoff/2026-12-05-queue-fold/`. Labels as in the calibration page.

## Choosing model and effort (MEASURED, small samples)

| Test | Setting | Result | Cost | Source |
|---|---|---|---|---|
| Fold trial, the same 26-line slice | Haiku | 9 wrong rows, 2 duplicates | 213,714 tokens | `2026-12-05-queue-fold/MODEL-EVAL.md` |
| | Sonnet low | 7 wrong, 4 duplicates | 134,966 | same |
| | Sonnet default | 3 wrong, 3 duplicates | 188,400 | same |
| | Opus default | 1 wrong, 2 duplicates | 199,833 | same |
| Check trial | Sonnet low | missed the planted duplicate | 105,797–166,104 tokens | same |
| 40 lines against a gold answer, both at medium effort | Opus | 37/40, 0 wrong actions | $20.09, 285 requests | `M/tbr-step5/handoff/checks/step-4.txt` |
| | Sonnet | 35/40, 3 wrong actions | $6.49, 171 requests | same |
| Blind effort test, 264 lines | Opus medium | 228/264; caught 24/24 plants | – | `M/step5/blind/score-blind.txt` |
| | Opus high | 230/264; caught 24/24 plants | – | same |
| Final brief | Opus high and Sonnet max | 59/66 each; Haiku max failed | – | `M/tbr-step5/handoff/handovers/*-1.md` |
| Checking quality | Sonnet/medium checkers | caught 87–88 % of plants on data lines (Opus: 100 %) | – | `M/step6/` waves |
| Second look | Opus over rows Sonnet passed | found citation faults in 6.2 % of them | – | `M/step6/STEP-7.md` |

- The first measurement recommended Sonnet. **The owner overrode it ("We want ZERO errors")**: Opus/high folds, fixers and verifiers, then a second Sonnet/medium check. The lead was Opus/high; the owner switched it to Sonnet twice and asked for Opus back both times.
- "Medium" was the environment's default effort (MEASURED). The owner renamed "default effort" to "Chosen Effort".

## Estimates against actuals

| Item | Estimate | Actual | Source |
|---|---|---|---|
| Model test, Opus | $15.5 | $20.09 (+30 %) | `M/tbr-step5/handoff/checks/step-4.txt` |
| Model test, Sonnet | $4.0 | $6.49 (+62 %) | same |
| Tranche 2 of the fold | 28 weekly points (about $510) | **18 points** | `M/step5/TRANCHE-2.md` |
| Step 6, wave 1 | 5 points | about 1 | `M/step6/WAVE-1.md` |
| Step 6, wave 3 | 0.7 point | 2 | `M/step6/WAVE-3.md` |
| Max fixers (scaled from plan A) | 2.5 weekly points | **7** | `M/tbr-step6/TOKEN-ALLOCATION.md` |
| Max, wave A (5 Opus verifiers) | 9.75 five-hour points | 14 (39 → 53 %, +44 %) | same |
| Max, Sonnet checker | 1.3 five-hour points | 1.0 | same |
| Ultra, Opus agent (scaled from Max) | 0.65 | 0.5 | same |
| Ultra, 103 checkers | about 30 five-hour, 9 weekly | 26 and 7 | same |
| Ultra, K-wave, predicted 5-hour reading | about 61 % | 60 % | same |
| Exam (13 agents planned, 28 ran) | 6–7 five-hour, 2 weekly | 8 and 3 | same |
| Exam answerer | 100–150k tokens | 210k on average | same |

**Lesson:** a per-agent figure scaled from another plan was wrong by up to about 3 times (2.5 → 7). Figures measured on the same plan in the session before were within about 20 %. Re-measure on the first wave after any plan change.

## Failures and limits

- **Usage limits hit:**
  - 99 % on account A on 6 Dec (agents stopped mid-write, three outputs empty);
  - 97 % of Pro's 5-hour window on 7 Dec (work sealed until the reset).
  - The owner then moved the stop line step by step (77 → 80 → 95 → 97 → 98 % of the 5-hour window). The standing rule: no launch at 95 % or more of either window.
- **Session depth: `create_session` was refused at depth 8 of 8** (resumes 9 and 10). This confirms the limit the skill reads from `lineage` (the parent folder's findings had it only from the API's report).
  - The owner then started sessions by hand at depth 0.
  - Later, one orchestrator ran at depth 7, with children at depth 8 that use subagents only (Compiler `handoff/2026-12-08-fold/desk/BRIEF.md`).
- **The chain reached resume 27,** not 21 as the parent folder's findings say.
- **Refused commands:**
  - `handover.py cleanup` (resume 8);
  - `setup --auto-archive on --hook-choice project`, refused by auto mode as oversight-related (resume 22);
  - a regeneration at the 97 % stop (resume 17).
- **Work lost:**
  - the owner's interrupt killed wave 8's seven agents;
  - the lead's worker restarted at about 01:08 on 8 Dec;
  - one grader's completion notice never arrived.
- **Pro containers wrote no token logs and could not read the plan,** so only the owner's readings counted there.

## Lessons for the skill

- **The fresh-session estimate starts too low for a large project.** `FRESH_BASE` assumes 22,000 tokens; this project's fresh sessions started at **72,873** (later 73,133, 73,532, 103,654, 104,535 and 65,171), and reading a handover took 2,000–18,327 tokens against the built-in 15,000.
  - With these figures two alerts recompute from 42 % to 14.5 % / 3.8 %, and from 36 % to −5.2 % / −17.6 %: some suggested fresh sessions would have cost more.
  - The project's own estimate of its loaded files (51.9 KB, about 13,000 tokens) was far below the measured start.
- **Context at hand-over** ranged from 163,697 to 613,703 tokens, with savings estimated from −15 % to 57 %. Context windows were 400,000 tokens in some sessions (resumes 19 and 27) and 1,000,000 in others, so read the window from `get_session`, not a default.
- **An agent's cost grows faster than its batch:** "about 36 lines an agent, not 140" (`M/HANDOFF.md`). Its requests each re-read a growing context.
- **Agents report only to the session that launched them,** so hand over at a wave boundary (at 30 % context or on the skill's SUGGEST), never mid-wave.
- **Saved settings die with each cloud container.** Every resume prompt had to carry the restore commands: `setup --apply`, `units.py calibrate ...`, `standards stop_at_plan_pct`, the budget.
  - Newer branches save only `.claude/tbr-standards.json` (`{"mode_default":"go"}`) in the repository.
- **Container clocks were not UTC;** commands ran with `TZ=UTC`.
- **Older installed copies lacked tools:** versions v6, v13, v14, v16 and v17 were installed in turn, and the older ones lacked `handover.py depth`, `cleanup` and `tbr.py begin`.
- **The report could not follow a plan switch:** it read "68 % before, 20 % after, change −48 points". And no step was both gated with `--spent auto` and logged done in the same session, so every step read "actual not measured" (`M/tbr-step6/handoff/REPORT.md`).
- **The handover-name parser garbled model fields** ("opus/high/medium").
- **`tbr.py seal` wanted the skill's absolute path,** which contains an organisation ID, inside a public resume prompt, so the handoff was left unsealed. This was fixed later on `ccr-67329ae2`: project-relative paths.
- **`tbr.py decision` takes its text only on stdin;** given as an argument, it fails without a clear message. Branch `tender-brahmagupta` hit the same thing.
- **The owner had to ask for the skill to be used** (7 Dec, about 09:25: "Literally run our skill"). After that the skill ran at every step: preflight, gate, check, log and handover.
- **Calibration rules the sessions settled on:**
  - gate on points per agent, not on effective tokens;
  - trust a weekly rise only at 5 or more points;
  - `stats.py compare` only at n ≥ 5;
  - calibrate each model on its own.
