# Update 2 (2026-12-11): plan figures used for the per-task usage charts

Adds to `Update 1` (branch `claude/brave-albattani-ej8h5e`) and `Update 1b` (the other Update 1, branch `claude/eager-brahmagupta-eafxl0`, copied here unchanged because it holds `corrections.md`, `compiler-sessions.md` and `unmerged-branches.md`). Kinds: MEASURED, DERIVED (arithmetic on measured figures), ESTIMATED, INFERRED. Dollars are list-price usage.

## The plans as published (web, checked 2026-12-11)

Free $0, Pro $20, Max $100, Ultra $200 a month. On 30 Oct 2026 Max 5x became Max and Max 20x became Ultra. Max = 5 x Pro for both the 5-hour session and the week; Ultra = 10 x Pro weekly, with no 5-hour limit once the account is verified (a temporary one before). Fable 5.x: Max and Ultra up to 50% of the weekly limit, inside it; Pro pays with usage credits at API prices; Free has none. Free's 5-hour limit varies with demand and is not published. Sources: claude.com/pricing and the Claude Help Center as quoted by geeky-gadgets.com (2026-11-29), TechRepublic (2026-12-07) and note.com guides (2026-11-27 to 2026-12-07).

This fits Update 1: the owner's account showed a 5-hour window as a new Ultra on 7-8 Dec and none on 10-11 Dec (INFERRED: verified in between), and the measured Max and Ultra figures differ by about 2 times weekly, as 5 x and 10 x Pro would.

## Dollars a point used (`work/hardest-evals/charts/make_plan_data.py`)

| Plan and limit | Haiku | Sonnet | Opus | Fable | Kind |
|---|---|---|---|---|---|
| Ultra, weekly | not measured | 20.8 | 25.6 | at least 4.85 | DERIVED from Update 1 (quiet span, 7-8 Dec); Fable: $315 of Fable bench runs moved the week 65 points |
| Ultra, 5-hour (before verification only) | not measured | 5.31 | 7.50 | - | DERIVED, Update 1 |
| Ultra, Fable allowance | - | - | - | at least 3.5 | DERIVED lower bound ($315 / 89 points), Update 1 |
| Max, 5-hour | not measured | 1.34 | 1.82 | - | DERIVED, Update 1 (tier INFERRED 5x) |
| Max, weekly | not measured | 8.8 | 12.1 | at least 2.42 | Opus DERIVED; Sonnet = 5-hour x 6.6 (MEASURED ratio); Fable = Ultra / 2 |
| Max, Fable allowance | - | - | - | at least 1.75 | Ultra / 2 (published rule) |
| Pro, 5-hour | not measured | 0.27 | 0.36 | credits | Max / 5 (published rule); Pro's own points-per-agent readings agree |
| Pro, weekly | not measured | 1.77 | 2.42 | credits | Max / 5; Ultra / 10 gives 2.08 and 2.56 |
| Free | - | - | - | none | not measured, not published |

Haiku was never measured on any plan, so no Haiku % is shown (corrected 2026-12-11 at the owner's request; this page first said Sonnet's rate was used for Haiku; log: [Update 3](../Update%203/README.md)). Update 1b `corrections.md` item 6: the Sonnet and Opus rates priced cache reads at 0.1 of input instead of 0.05, so they may be up to about 2 x too high, and the % per task up to about 2 x too low. This replaces the earlier charts' $9.00 Ultra figure (account A's low figure, `corrections.md` item 9) and the Pro x 5 / x 20 Max columns (item 8).

## Usage counts by plan (Update 1, MEASURED readings, ESTIMATED per agent)

| Agent | Pro 5-hour | Pro week | Max 5-hour | Max week | Ultra 5-hour | Ultra week |
|---|---|---|---|---|---|---|
| Opus high agent | 10-12 | 2 | 1.95-2.8 | 0.37-0.4 | 0.47-0.5 | 0.14 |
| Sonnet medium agent | - | - | 1.0 | 0.2 | 0.25-0.3 | 0.07-0.08 |

A full 5-hour window equals about 6.3 weekly points on Pro, 6.6 on Max and 3.7 on Ultra (before verification).

## The nine hard tasks, all attempts (failed included), share of each limit

From the charts in `work/hardest-evals/charts/plan-usage/` (redrawn 2026-12-11 without Haiku; Sonnet and Opus cells are lower bounds, up to 2x per item 6): Ultra weekly 0.0046% (Sonnet medium) to 0.22% (Fable high, at most); Max 5-hour 0.071% to 1.9%; Max weekly 0.011% to 0.44%; Pro 5-hour 0.35% to 9.6%; Pro weekly 0.054% to 1.5%. First version of this line: Ultra weekly 0.01% (Haiku low) to 0.41% (Sonnet max); Max 5-hour 0.15% to 6.5%; Max weekly 0.02% to 0.99%; Pro 5-hour 0.76% to 32%; Pro weekly 0.12% to 5.0%. Fable 5.2 ladder tasks: at most about 1.3% of Ultra's Fable allowance each on average (2.5% on Max).

"Update 11" was asked for but does not exist on any branch on 2026-12-11; only the base folder, Update 1 (two versions) and this Update 2.
