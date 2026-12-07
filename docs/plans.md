# What the plans taught us about usage

Figures are labelled MEASURED (read by the account's owner from the plan's usage page, or by the scripts) or ESTIMATED. Nothing here comes from a Free account: none was available.

## Pro (MEASURED, one long session of subagent work, 7 Dec 2026)

- The 5-hour window binds, not the week. One wave of three Opus agents at high effort (181k, 215k and 189k tokens) plus the orchestrator's turns moved the 5-hour window from 30 % to 66 % and the week from 5 % to 11 %. A later verifier (243k tokens) and the orchestrator's work took the window to 97 % and the week to 16 %.
- ESTIMATED from those readings: about 10 to 12 window points and about 2 weekly points an agent. A window's worth of work is about 6 agents; a week of the same work would take about 3 to 4 windows.
- Plan readings could not be read by the scripts in that environment (the probe returned no limits), so every figure above came from numbers the owner typed. The reading was asked before each launch, and no agent was launched at 95 %.
- The weekly reset and the 5-hour reset are separate clocks. After the window resets the work can go on; the week only matters once it nears the stop line.

## The earlier plan (MEASURED earlier in the same project; the repo labels its account Ultra, not re-checked here)

- The weekly window bound. About 0.13 weekly point an agent; dollars per point about $18.1 (low) to $27.2 (high).

## Free (not measured)

No Free account has been read. Do not assume either window binds. Measure it the way the others were: `evaluator.py percent --save` from two readings, or `evaluator.py calibrate` (about 1 to 2 points of usage), and label the plan `free` with `evaluator.py account --plan free`.

## What changed in the logic

When no window is named, the budget and the gate now use the window whose point buys the fewest dollars (`binding_window` in `scripts/tbr.py`), because that window fills first. Before, they always assumed the weekly window, which on Pro would have allowed about six times more work than the 5-hour window could hold. With one calibrated window the choice is unchanged; a window named with `--window` still wins. Test: `scripts/selftest_windows.py`.
