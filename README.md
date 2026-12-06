# Token Evaluator: token-budget-runner skill

A Claude Code skill that runs a task inside a token or plan-usage budget. It measures usage, estimates cost, picks the model and effort for itself and every subagent, stops before the limit with a checked handoff, and resumes after a reset.

## Install (Claude Code)

1. Copy `skill/token-budget-runner/` to `~/.claude/skills/token-budget-runner/` (all projects) or to `.claude/skills/token-budget-runner/` in one project. `dist/token-budget-runner.skill` holds the same folder as one file, for uploading to Claude.
2. Plan-limit readings need no setup: `token_counter.py limits --probe` takes one for the price of a small Haiku request. For a free reading on every refresh, set the status line in `~/.claude/settings.json`:
   `"statusLine": {"type": "command", "command": "python3 ~/.claude/skills/token-budget-runner/scripts/statusline_logger.py", "refreshInterval": 60}`
3. Run `python3 ~/.claude/skills/token-budget-runner/scripts/selftest.py`. It must end with "0 failed".
4. Run the same script with `--live` in a signed-in Claude Code. It sends one small request and compares the counter with Claude Code's own figures. It passed on Claude Code 2.1.337 (see `RESULTS.md`); run it again after a Claude Code update.

The scripts need Python 3.8 or later and nothing else.

## Contents

| Path | What it is |
|---|---|
| `skill/token-budget-runner/SKILL.md` | The skill instructions |
| `skill/token-budget-runner/scripts/token_counter.py` | Tokens and list-price dollars from Claude Code logs, by 1m to 1w spans and by project, model, effort or session; plan limits; a session's spend and context |
| `skill/token-budget-runner/scripts/tbr.py` | Task folder, evidence, ledger, measured budget gate, estimate, plan check, handoff seal, resume brief and scheduling |
| `skill/token-budget-runner/scripts/statusline_logger.py` | Status line that records plan usage %, reset times and effort |
| `skill/token-budget-runner/scripts/selftest.py` | 108 offline checks, plus `--live` |
| `dist/token-budget-runner.skill` | Packaged skill |
| `RESULTS.md` | What was measured, with the figures, and what is still untested |

## Tests

Every harness, input and result is in `tests/`. The ones under `tests/live/` and `tests/tier-round3/` start real Claude Code sessions and spend real usage; the rest are offline.

| Path | What it tests | Real sessions |
|---|---|---|
| `tests/live/limits/` | plan readings, what one percent of the plan is worth, the price table | yes |
| `tests/live/counter/` | the counter against Claude Code's own totals: long, subagent, resumed, forked and compacted sessions, then every session on the machine | yes |
| `tests/live/e2e_live.py`, `tests/live/resume/` | light mode, a measured stop with scheduled resumes, a kill mid-step | yes |
| `tests/live/permissions_live.py` | which commands an unattended run may use | yes |
| `tests/live/overhead.py` | what the procedure costs, from the stored runs | no |
| `tests/tier-round3/` | whether stronger models are needed; `summary.py` recomputes every figure | yes (`summary.py`: no) |
| `tests/turns/` | how well a model predicts its own request count; `analyze.py` recomputes | yes (`analyze.py`: no) |
| `tests/estimate/` | accuracy of the cost formula | no |
| `tests/mutation/` | 17 planted bugs the self-test must catch | no |
| `tests/scale/` | a 100,000-request log totalled exactly | no |
| `tests/routing/`, `tests/tier-round1/`, `tests/tier-round2/`, `tests/e2e/`, `tests/baselines/`, `tests/reference/` | earlier rounds, kept as run | - |

## Results

See [RESULTS.md](RESULTS.md).
