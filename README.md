# Token Evaluator: token-budget-runner skill

A Claude Code skill that runs a task inside a token or plan-usage budget. It measures usage, estimates cost, picks the model and effort for itself and every subagent, stops before the limit with a verified handoff, and resumes after a reset.

## Install (Claude Code)

1. Copy `skill/token-budget-runner/` to `~/.claude/skills/token-budget-runner/` (all projects) or to `.claude/skills/token-budget-runner/` in one project. `dist/token-budget-runner.skill` holds the same folder as one file, for uploading to Claude.
2. For plan-limit readings, set the status line in `~/.claude/settings.json`:
   `"statusLine": {"type": "command", "command": "python3 ~/.claude/skills/token-budget-runner/scripts/statusline_logger.py", "refreshInterval": 60}`
3. Run `python3 ~/.claude/skills/token-budget-runner/scripts/selftest.py`. It must end with "0 failed".
4. Run the same script with `--live` in a signed-in Claude Code. It sends one small request and compares the counter with Claude Code's own figures. It passed on its first real run, on Claude Code 2.1.337 (see `RESULTS.md`).

The scripts need Python 3.8 or later and nothing else.

## Contents

| Path | What it is |
|---|---|
| `skill/token-budget-runner/SKILL.md` | The skill instructions |
| `skill/token-budget-runner/scripts/token_counter.py` | Token usage from Claude Code logs by 1m to 1w spans and by project, model or session; plan limits; session context |
| `skill/token-budget-runner/scripts/tbr.py` | Task folder, evidence, ledger, budget gate, estimate, plan check, handoff seal and verify, resume scheduling |
| `skill/token-budget-runner/scripts/statusline_logger.py` | Status line that records plan usage % and reset times |
| `skill/token-budget-runner/scripts/selftest.py` | 70 offline checks, plus `--live` |
| `dist/token-budget-runner.skill` | Packaged skill |
| `tests/` | Every test harness, input and result; see `RESULTS.md` |

## Results

See [RESULTS.md](RESULTS.md).
