# Measurements made after the base folder's sources, with dates

The base folder points at `RESULTS.md` sections 1 to 13 on `main` (last commit 2026-12-07). Since then five branches of this repository measured more, and none of it is on `main` yet. This page gives each one's dates, headline figures and where the full record is, so nothing is copied twice. Figures are MEASURED unless marked; dollars are list price.

## 1. Pricing and token counts checked against real sessions (2026-12-10)

Branch `claude/magical-ritchie-mm5f44`, commit `5aa09ff` (2026-12-10 23:51:40 UTC; retrieved 2026-12-11 20:32:01 UTC), `RESULTS.md` new section "14. Pricing and token counts checked against real sessions". 138 real `claude -p` runs on Claude Code 2.1.345, about $2.90.

- The counter's price equalled Claude Code's own `costUSD` to the cent (or to $0.0000001) for fast mode (Opus 5.5, Fable 5.2), web search (Haiku 5.5), Haiku 5.5 prompts over 100,000 tokens, a session after `/compact`, and an advisor call (Sonnet 5.5 with an Opus 5.5 advisor).
- Gaps found and fixed: each web search is its own unlogged request (the counter was exactly $0.01 short per search); advisor tokens live only in `usage.iterations`.
- Tokens of text a model reads, 47 samples, current tokenizer (Haiku 5.5, Sonnet 5.5, Opus 5.5, Fable 5.2 and Opus 4.8 identical): characters a token JSON 2.02, prose 2.68, code 2.38, command output 1.95. Haiku 4.5 and Sonnet 4.6 need 11 to 28 % fewer tokens. Claude Code's Read tool adds 1.88 tokens a line plus 128 a read.

## 2. Harder suites, verification run (2026-12-10)

Branch `claude/charming-galileo-bpej0j`, commit `fff5163` (2026-12-10 21:51:47 UTC; retrieved 2026-12-11 20:32:01 UTC), `work/harder-evals/verify/SUMMARY.md`.

- tier3: Haiku 5.5 low 4 runs (0, 8, 9, 11 of 12; $0.01 to $0.05 a run); Sonnet 5.5 medium 2 runs (11, 12 of 12; $0.93, $1.11).
- tier3tools: every run solved 4 of 4 (Haiku low $0.31 to $0.86, Sonnet medium $0.78, $0.88).
- Verdict: the hardened suites do not separate Haiku low from Sonnet medium.

## 3. Ten-task baseline, every model and effort, 3 repeats (2026-12-10 22:01 to 2026-12-11 05:37 UTC)

Branch `claude/eager-galileo-9g5zpo`, commit `b8fc529` (2026-12-11 19:59:26 UTC; retrieved 2026-12-11 20:32:01 UTC), `tests/live/evaluator/baseline-10x-2026-12/` (`runs.csv`, `runs.jsonl`, `summary.md`, `HANDOFF.md`); next step in `calibration/HANDOFF.md`. Claude Code 2.1.341 and 2.1.345.

- 600 runs (10 tasks x 4 current models x 5 efforts x 3), 534 passed, 766,787,630 tokens, $610.57, 7.6 hours wall time over 8 workers. Timeout 2,400 s, cap $25 a run.
- Passes of 30 by effort low / medium / high / xhigh / max: Haiku 24, 23, 25, 26, 24; Sonnet 27, 29, 30, 28, 22; Opus 28, 30, 30, 26, 22; Fable 30, 30, 30, 27, 23.
- By model (150 runs each): Haiku 122 passed, 314.5M tokens, $9.70; Sonnet 136, 204.7M, $102.19; Opus 136, 145.7M, $171.46; Fable 140, 101.8M, $327.22.
- 66 failures: 26 wrong, 31 timeouts (all xhigh or max on levels 8 to 10), 9 replies past the 128,000-token output limit. Token figures of stopped runs are floors.
- 90 to 95 % of every run's tokens are cache reads; output 3 to 5 %. The highest of 3 repeats used a median 1.2 x the lowest (up to 7 x).
- The session-log total equalled Claude Code's own in all 569 runs that reported one; logged effort equalled the effort asked in 600 of 600.
- The plan readings of this run are the Ultra and Fable-limit calibration in [calibration-by-plan.md](calibration-by-plan.md).
- Suite v3 (five harder graded-in-parts tasks) is built and tested offline only; its calibration probe waits for the weekly reset of Thu 2026-12-17 05:00 UTC or the user's go-ahead to run on extra usage.

## 4. Hardest suites: tier4 ladders and tier4tools (2026-12-10 to 2026-12-11 20:21 UTC)

Branch `claude/tender-brahmagupta-vrjbk7`, last commit `33eeea7` (2026-12-11 20:21:38 UTC; retrieved 2026-12-11 20:32:01 UTC), `RESULTS.md` new section "14. Hardest suites"; records in `work/hardest-evals/`.

- First chain, 214 calls: $82.65 MEASURED plus $96.12 ESTIMATED for 33 timed-out calls charged at the per-call ceiling (Haiku $0.18, Sonnet $2.58, Opus $3.60, Fable $6.48 for 1,200 s). Second chain, 117 calls: $35.28 plus $76.14 ESTIMATED (19 timeouts). tier4tools, 11 runs: $24.76.
- Whole task to the shared-task run: about $501 of a $706.67 budget (MEASURED $296 plus ESTIMATED $204).
- Max effort raised a ladder horizon in 3 of 20 family runs (first chain) and 7 of 12 (second chain), one instance each. Every failed call of a Max setting in the first chain was a timeout.
- Same nine hard tasks, output tokens per task: settings that passed needed 3.5 to 51 times the tokens of the cheapest one. Over the five tasks every setting passed: Haiku low 73,537 tokens ($0.04), Opus high 72,587 ($1.69), Sonnet medium 219,748 ($2.32), Sonnet max 198,199 ($2.07), Opus max 197,629 ($4.00), Haiku max 479,425 ($0.25).
- Cost per task passed, nine hard tasks, failed attempts included: Haiku low $0.023, Haiku max $0.152, Opus high $0.473, Sonnet medium $0.487, Opus max $0.897, Sonnet max $1.084 (`work/hardest-evals/charts/cost_per_pass_hard.json`).
- Plan-usage % per task for Ultra weekly, Ultra Fable-only, Pro and Max (5-hour and weekly): `work/hardest-evals/charts/plan-usage/`. Their Pro and Max figures are scaled guesses; see [calibration-by-plan.md](calibration-by-plan.md).
- 2026-12-11: 17 Fable 5.2 calls refused by the Fable limit ("resets Dec 17, 5am UTC").
- Skill defects found: `tbr.py gate --spent auto` misses earlier sessions and `evaluate.py`'s calls; the handover alert ignores the cost of restarting running work; 2.78 characters a token is 2 x wrong on JOIN (1.45 measured); the handover tool copies the plan cell into the effort field; `tbr.py decision "text"` needs standard input.

## 5. Orchestrator default (2026-12-09)

Branch `ccr-7b0f6c83-f8vwt5`, commit `cba5352` (2026-12-09 19:13:49 UTC; retrieved 2026-12-11 20:32:01 UTC): `defaults/routing.json` sets the orchestrator to `opus/high` instead of `opus/medium`, marked provisional, pending testing. No measurement behind it yet.

## 6. What the Compiler project's sessions learned about measuring (2026-12-07 and 08)

From Compiler `handoff/2026-12-06-merge/tbr-step6/TOKEN-ALLOCATION.md` (branch `ccr-5de7fa6e-ud0c6z`, file last changed 2026-12-08 04:08:25 UTC; retrieved 2026-12-11 20:32:15 UTC), not recorded in this repository:

- **A subagent's completion notice counts its context, not its spend** (2026-12-07 22:10 UTC: a notice of 206,689 against 205,958 cache writes and 10.6M raw tokens in its log). Notice-based calibrations were about 5.1 x too small and were replaced by effective tokens from the logs.
- **Size a wave by context:** about 1 five-hour point on Max per 86,000 notice tokens (2026-12-07 21:15 to 22:10).
- **The lead is cheap beside an agent,** but each lead request re-reads its whole context: 61 lead requests at a 250,000-token context cost about 1.1M effective tokens (2026-12-07 22:21 to 22:36), and a lead at about 430,000 tokens was 5.6 % of a 103-agent wave (23:22 to 23:43).
- **The owner's reading and the probe agreed** on the 5-hour window at every check, and differed by at most one point on the week (2026-12-07 22:01 to 22:21).
- **Launch rule used:** no agent at 95 % or more of either window, stop by 97 %, size each wave so `current + agents x points an agent` stays under 95 % of the binding window.
- **Planted errors as a quality check:** Sonnet/medium checkers caught 88 % of planted small-digit errors in data lines (180 of 206 on 2026-12-07 23:22 to 23:43), Opus/high verifiers 10 of 10 and 4 of 4 (2026-12-08 02:09 to 02:55).
- The Compiler step 6 run as a whole: 492,214,170 tokens, 42,629,897 effective, $166.20, 2,840 requests in 6 sessions over 10 h 44 min (report written 2026-12-08 01:28 UTC).
