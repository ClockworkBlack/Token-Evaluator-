BUDGET normal (plan high total plus 10% reserve), list-price usd | RESERVE 10% | SPEND SOURCE token_counter.py / tbr.py gate --spent auto --unit usd (MEASURED)
SESSION opus/high (resumed orchestrator; step 1 ran at fable/max) | NEEDS C (review, tuning and analysis in session); builds run in subagents at the tier each row names
# | step | tier | model/effort | est high | time | done when
0 | setup | - | - | 2 requests | - | request.md saved
1 | Design both suites; write BUILD-SPEC, rng.py, exemplar family TRACE, ladder.py, grade4.py | D | fable/max (in session) | $9.00 | 20 min | ladder.py selfcheck passes for TRACE; reference grades all its levels; wrong answers fail
2 | Seven more families (COUNT, SLIDE, ORDER sonnet/medium; LOGIC, INDUCE, JOIN, SPEC opus/high) and the evaluate.py ladder mode (opus/high), in parallel subagents | C | opus/high and sonnet/medium (subagents) | $22.00 | 30 min | every family selfcheck returns no failure; selftest_eval.py and selftest.py 0 failed
3 | Independent solvers written from the prompt text only (not the generator source), 4 subagents | B | sonnet/medium and opus/high (subagents, not the authors) | $11.00 | 20 min | each solver's answer passes the family's own check on levels 1-5, seeds 1-3
4 | check4.py (reference passes, wrong fails, robustness, determinism on 3 Python versions, two-way keys, nothing hidden in prompts), freeze instances | B | opus/high (in session) | $6.00 | 15 min | check4.py: 0 failed
5 | Probe 1: Haiku 5.5 low, all levels, 2 reps, no stop rule | A | haiku/low (claude -p) | $3.00 | 15 min | pass rate per family and level MEASURED
6 | Re-base level tables on the probe, rebuild, recheck | B | opus/high (in session) | $3.00 | 10 min | check4.py 0 failed on the tuned build
7 | Probe 2: Sonnet 5.5 medium 2 reps; Opus 5.5 high 1 rep on the upper levels (no Fable, no Max: standing user decisions) | A | sonnet/medium, opus/high (claude -p) | $27.00 | 45 min | horizons per family MEASURED for 3 models
8 | tier4tools: certificate ladders with tools (SUBSET, PACK, FACTOR, LATIN), builders in subagents, grader, checks | C | sonnet/medium and opus/high (subagents) | $16.00 | 30 min | every certificate verifier accepts the planted solution and rejects 3 wrong ones; given/ holds no solution
9 | Probe 3: tier4tools on Haiku 5.5 low x2 and Sonnet 5.5 medium x1 with a per-run cap | A | haiku/low, sonnet/medium (claude -p) | $11.00 | 40 min | levels solved per family MEASURED
10 | Results page, routing notes, README, all selftests, dist rebuild, commit and push | B | opus/high (in session) | $6.00 | 15 min | selftest.py 0 failed; pushed to claude/tender-brahmagupta-vrjbk7
TOTAL $114.00 high (expected about $70) | FITS yes: budget is the total plus the 10% reserve
