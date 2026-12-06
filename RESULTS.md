# Test results

Run on 6 December 2026, in Claude's cloud workspace, where Claude Code is installed but not signed in.

## Scripts: `tests/` and `skill/.../scripts/selftest.py`

- 70 of 70 offline checks pass on Python 3.8, 3.9 and 3.13, with compressed Codex logs readable in an isolated environment.
- A 100,000-request synthetic log was totalled exactly.
- Six deliberate bugs planted in copies of the scripts were all caught (2 to 6 failing checks each).
- The synthetic logs reproduce published Claude Code log problems: streaming duplicates, rows with zeroed counters, replayed history, subagent logs and a daylight-saving change.

## Token counter against a real request: `selftest.py --live`

Run later on 6 December 2026, in a cloud workspace where Claude Code 2.1.337 was signed in. The check sent one real request (on Haiku; session `5f733095-1ed8-4398-93eb-0bd6ec1f8882`) and compared the counter's totals from the session log with the usage Claude Code reported for it.

| Field | Claude Code | Counter |
|---|---|---|
| input | 2 | 2 |
| cache_write | 10,943 | 10,943 |
| cache_read | 13,918 | 13,918 |
| output | 4 | 4 |

Result: **LIVE CHECK PASSED** (exit 0). All four fields match. This is one short request, not a test across long sessions.

## Model and effort routing: `tests/routing/`

- Round 1, 16 steps: Sonnet matched all 16; two Haiku runs matched 31 of 32.
- Round 2, 24 steps with tightened wording: three Haiku runs matched 72 of 72.

## Model tiers on harder work: `tests/tier-round1/`, `tests/tier-round2/`

11 tasks with hidden tests: SemVer ordering, a strict duration parser, a bug fix with extra hidden defects, a Simpson's-paradox decision, two scheduling optimisations, a timezone log count, a logic puzzle, Python tracing, a weighted sum, and an expression evaluator checked on 426 cases.

| Model and effort | Passed |
|---|---|
| Haiku, low (2 runs) | 22 of 22 |
| Haiku, high | 11 of 11 |
| Sonnet, medium (2 runs) | 22 of 22 |
| Opus, high | 11 of 11 |

The stronger tiers were not shown to be needed on these self-contained tasks. Long, ambiguous or large-context work and person-judged writing were not tested.

## Estimation: `tests/estimate/`

Predicting the second half of each session from the first half:

| Test | Raw tokens | Cost-weighted |
|---|---|---|
| Five independent steady sessions | within 4% | within 11% |
| Work changed mid-run, no adjustment | 36% low | 73% low |
| Same, with the planned reading given | 7% high | 1% low |
| Build conversation, five rolling forecasts | 10% mean error, 32% worst | up to 4 times off |

The `high` figure covered raw tokens every time. It covered the weighted figure in 3 of 5 conversation forecasts, so the skill doubles the weighted ceiling, holds a reserve for one context rewrite, and re-measures after every step.

Run `python3 tests/estimate/evaluate.py` to recompute the session table (it imports `tbr.py` from `skill/`). The 6 KB and 20 KB read files were random text generated for the test and are not included.

## End to end: `tests/e2e/`

A Sonnet session stopped at the budget gate after step 1 and sealed a handoff. A fresh Sonnet session resumed from the handoff alone, applied the user's mid-task decision recorded by the first session, and finished. The request and the decision were kept verbatim, and all evidence files and the ledger are included. The totals were $20 above the true figure because the first session rounded each row; the skill now keeps full precision until the final output. `tests/baselines/` holds the same task done without the skill by Haiku and Sonnet, both matching `tests/reference/ref.json`.

## Subagent token figures

A subagent's completion notice reports its final context size, not its spend: 40,967, 44,021 and 45,032 tokens after 0, 2 and 5 tool calls.
