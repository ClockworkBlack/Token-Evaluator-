# Platforms: what works where

The same commands work on every Claude surface that can run Python. Where a surface cannot, the skill still runs, with fewer measured figures.

| Surface | Scripts | Spend | Plan reading | Files that last |
|---|---|---|---|---|
| Claude Code CLI, desktop, IDE extension | yes | MEASURED from logs | `token_counter.py limits --probe` | yes |
| Claude Code on the web (cloud sessions) | yes | MEASURED from this session's logs | `limits --probe`, or ask for `/usage` as a card (`tbr.py cards reading`) | the repo; `$TBR_HOME` lasts only as long as the container |
| Claude apps (desktop, web, mobile) with code execution | yes | explain-usage totals where listed (MEASURED), else text length (ESTIMATED) | ask the user for Settings > Usage as a card (`tbr.py cards reading`), then `evaluator.py reading <percent> --window five_hour --platform claude.ai` | only in a project, repo or connected folder |
| Any surface with no code execution | no | ESTIMATED by hand with the formula | ask the user for a reading as a card (`tbr.py cards reading`) | none |

## What degrades without a shell

- No log reading: ask the user, as a card (`tbr.py cards reading`), for a /usage (Claude Code) or Settings > Usage (apps) reading at the start and before each stop decision. Every spend figure is ESTIMATED.
- No `prefs.py`: saved defaults do not last. Ask the user, as a card, to put them in project instructions or memory ("Token budget: Make It Go; show usage %; charts never"). If such a line is there, use it and do not ask.
- No charts files: give a plain-text table and a one-line takeaway instead.
- No scheduling: give the resume prompt and reset time, and say it will not continue on its own.
- Files (handoff, ledger, charts) need a project, repo or connected folder. Without one, keep the handoff in the conversation and tell the user to copy it.

## Claude apps

- Old-chat cleanup: no session tools, so archive by hand: `handover.py link --manual` after the user starts the new chat, then `handover.py cleanup --manual` (SKILL.md section 7b).

- Fresh-session check: no session log exists, so record the context size by hand first: `handover.py context --pct P | --tokens N | --chars N` (see SKILL.md section 8), then `handover.py check`. ESTIMATED, valid 6 hours.

- Mode: the default belongs in project instructions or memory.
- Spend: explain-usage JSON totals passed to `tbr.py estimate --usage`; otherwise `--context-chars`.
- Dollars per point: from a Claude Code calibration on the same account, entered with `evaluator.py calibration add`.
- Gate with `--spent <figure>` and `--unit usd` or `points`.
- `evaluator.py platforms` lists what each platform can measure.

## Setup in Claude Code (once)

1. Put the skill folder at `~/.claude/skills/token-budget-runner/` (all projects) or `.claude/skills/token-budget-runner/` (one project). `install.py` in the repo does this.
2. Plan readings work without setup through `limits --probe`. For free readings on every refresh, set the status line in `~/.claude/settings.json` to `python3 ~/.claude/skills/token-budget-runner/scripts/statusline_logger.py` with `"refreshInterval": 60`. Already have one? The top of statusline_logger.py shows how to chain it.
3. Run `scripts/selftest.py`; it must end with "0 failed". `--live` also checks the counter against one real request.

## Claude apps (once)

Upload `dist/token-budget-runner.skill` under Settings > Capabilities > Skills. Turn on code execution. For files that last, use a project with a connected folder or repo.
