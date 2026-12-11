# What the plans taught us about usage

Figures are labelled MEASURED (read by the account's owner from the plan's usage page, or by the scripts) or ESTIMATED. Nothing here comes from a Free account: none was available.

## The plans as published (checked on the web 2026-12-11)

Sources: claude.com/pricing and the Claude Help Center, as quoted by geeky-gadgets.com (2026-11-29), TechRepublic (2026-12-07) and note.com guides that cite the official pages (2026-11-27 to 2026-12-07).

- On 30 Oct 2026 the individual plans were renamed: Max 5x became **Max** and Max 20x became **Ultra**, same prices. Plans now: **Free** $0, **Pro** $20 a month ($17 billed yearly), **Max** $100, **Ultra** $200.
- **Max** has 5 times Pro's usage, for both the 5-hour session and the week. **Ultra** has 10 times Pro's weekly usage, and verified Ultra accounts have **no 5-hour limit** (unverified ones get a temporary one; no "Current session" bar in Settings > Usage means verified). This repo's account shows no 5-hour window, as a verified Ultra account should.
- **Fable 5.x:** on Max and Ultra, included up to **50% of the weekly limit** (inside it, not extra); on Pro, billed as usage credits at API prices; not on Free. The Help Center says Fable uses limits faster than other models. This account hit its Fable allowance on 2026-12-11 (reset 2026-12-17 05:00 UTC).
- **Free:** a 5-hour limit whose size changes with demand and is not published; no Claude Code and no Fable.
- After a limit, Pro, Max and Ultra can switch to pay-as-you-go usage credits at API prices if enabled (credits bought from 7 Dec 2026 expire after 12 months). Max and Ultra also get $100 and $200 of monthly API credits, which do not pay for app or Claude Code usage.

What the charts in `work/hardest-evals/charts/plan-usage/` use: the owner's measured Pro, Max and Ultra figures from `updates in repo/Update 1` with the published ratios; the table and caveats are in `updates in repo/Update 2/README.md`. The earlier $9.00 Ultra figure belongs to an earlier account (account A) and is superseded.

## Pro (MEASURED, one long session of subagent work, 7 Dec 2026)

- The 5-hour window binds, not the week. One wave of three Opus agents at high effort (181k, 215k and 189k tokens) plus the orchestrator's turns moved the 5-hour window from 30 % to 66 % and the week from 5 % to 11 %. A later verifier (243k tokens) and the orchestrator's work took the window to 97 % and the week to 16 %.
- ESTIMATED from those readings: about 10 to 12 window points and about 2 weekly points an agent. A window's worth of work is about 6 agents; a week of the same work would take about 6 windows (corrected 2026-12-11 from "3 to 4", updates in repo/Update 1b corrections.md item 7: these readings moved the week 13 points for 82 five-hour points, about 6.3 to 1, so a full window is about 16 weekly points).
- Plan readings could not be read by the scripts in that environment (the probe returned no limits), so every figure above came from numbers the owner typed. The reading was asked before each launch, and no agent was launched at 95 %.
- The weekly reset and the 5-hour reset are separate clocks. After the window resets the work can go on; the week only matters once it nears the stop line.

## Account A, the plan before Pro (MEASURED earlier in the same project; first written here as "Ultra")

- Corrected 2026-12-11 (updates in repo/Update 1b corrections.md items 2 and 5): this was account A, not Ultra; Ultra was measured on 7-8 Dec (`updates in repo/Update 1/calibration-by-plan.md`).
- The weekly window bound. About 0.13 weekly point an agent; dollars per point at least $18.1. The $27.2 once given as the high end is not an upper bound: it priced cache reads at 0.1 of input where Sonnet and Opus read at 0.05, and rests on 3 points.

## Free (not measured)

No Free account has been read. Do not assume either window binds. Measure it the way the others were: `evaluator.py percent --save` from two readings, or `evaluator.py calibrate` (about 1 to 2 points of usage), and label the plan `free` with `evaluator.py account --plan free`.

## What changed in the logic

When no window is named, the budget and the gate now use the window whose point buys the fewest dollars (`binding_window` in `scripts/tbr.py`), because that window fills first. Before, they always assumed the weekly window, which on Pro would have allowed about six times more work than the 5-hour window could hold. With one calibrated window the choice is unchanged; a window named with `--window` still wins. Test: `scripts/selftest_windows.py`.
