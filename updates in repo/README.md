# Updates in repo

> **Read [Update 1](Update%201/README.md) first (11 Dec 2026).** Pro, Max and Ultra are now calibrated, and the account labelled Ultra below was most likely the plan before Pro. Where this folder and Update 1 differ, Update 1 wins ([Update 1/corrections.md](Update%201/corrections.md)).

Everything this project knows, in one place, **without copying what is already written elsewhere**. Measured facts that already have a home are listed here as pointers only; the files in this folder hold just what was not in the repository before (compiled 2026-12-11).

## New in this folder

| File | What it adds |
|---|---|
| [calibration-by-plan.md](calibration-by-plan.md) | One table per account type (Free, Pro, Max 5x, Max 20x, Ultra, Team/Enterprise, API key): what is measured, what is derived, what is unknown, and exactly how to calibrate each one. New derived figures for Ultra (whole-week size, reset time, a second weekly sub-window). |
| [plans.json](plans.json) | The same, machine-readable: one entry per plan with status (measured / not measured), the label each script uses, and the new derived Ultra fields. Measured Ultra numbers are referenced, not repeated. |
| [session-and-platform-findings.md](session-and-platform-findings.md) | What the 2026-12-07 sessions learned about session depth, opening and tracking sessions, Claude chat / Cowork, and permission checks. These were written into the skill's instructions but never recorded as findings. |
| [Update 1/](Update%201/README.md) | Calibration of Pro, Max (most likely 5x) and Ultra from the Compiler sessions; account timeline; the Fable-only limit; findings on unmerged branches; corrections; new open items. |
| [open-items.md](open-items.md) | Untested items and inconsistencies found while compiling, that are not already in RESULTS.md "What is still untested". |

## Already in the repository (pointers, not copies)

| Topic | Where |
|---|---|
| What one weekly point is worth on the Ultra account ($6.4 to $25 list price, all lower bounds), per-point tables, per-model fit | `RESULTS.md` sections 1, 8, 9, 12; `skill/token-budget-runner/defaults/measured.json` |
| Raw Ultra data (1,009 plan readings, calibrations, bench, daily usage) | `tests/live/evaluator/ultra-cloud-2026-12/` |
| List prices per model, cache weights, characters per token | `RESULTS.md` sections 1, 8, 9 |
| Cost and accuracy of every model and effort (124 runs, 14 models) | `RESULTS.md` section 11; `defaults/run-costs.json`, `defaults/routing.json` |
| Harder suites pilot | `RESULTS.md` section 13; `tests/tier3-hard`, `tests/tier3-tools` |
| Estimate accuracy, request counts, stop and resume, counter accuracy | `RESULTS.md` sections 2 to 7 |
| How to calibrate and compare plans (commands) | `skill/token-budget-runner/EVALUATOR.md` sections 1, 2, 4, 8; `references/measuring.md` "Plan limits" |
| Every surface: install, first run, what differs | `docs/platforms.md`; `skill/token-budget-runner/references/platforms.md` |
| Where data lives, privacy | `docs/privacy.md` |
| Hook behaviour in cloud sessions (`CLAUDE_SKILL_DIR` empty) | `README.md` "Getting the prompt hook with the skill" |
| Session depth, fan-out, verify-open, track, chat/Cowork fallbacks (as instructions) | `skill/token-budget-runner/SKILL.md` sections 0, 7b, 8, 10; `references/handoff-resume.md`; `references/orchestration.md` |
| What is still untested (main list) | `RESULTS.md` "What is still untested" |
| Ideas | `docs/ideas.md` |
