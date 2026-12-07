# Setup cards and saved defaults

Read this at first use, or when the user asks to change a default.

## When to ask

- Run `prefs.py list` first. Anything it shows as "this project" or "All Time" is already answered: do not ask it again.
- Make It Go (`tbr.py mode` prints `DEFAULT go`, or `make_it_go` is true, or the user said "make it go"): ask nothing. Use the saved defaults, else the built-in ones.
- Otherwise ask only the unanswered cards, all at once.

## How to ask

- Where the surface has a question tool (AskUserQuestion in Claude Code), ask one call with up to 4 questions. Each option is a short label plus one plain line. The recommended option is first and ends in "(Recommended)".
- Where it has none (some app surfaces), ask a short numbered list the user can answer in one line, such as "1a 2a 3b 4a".
- After each answer, ask in the same card or line: keep it for "this project" or for "All Time"? Write "All Time" with a capital A and T, every time.
- Save with `prefs.py set KEY VALUE --scope project` or `--scope alltime`.

## The four setup cards

| Card | Options (first is the default) | Saved as |
|---|---|---|
| Budget | Just use normal amount (Recommended); a % of the plan; a token amount; a dollar amount at list price | `budget.default` (normal, or e.g. 40%, 2M, 5 usd) |
| Show numbers as | Usage % of my plan (Recommended); tokens; credits; dollars (list prices only) | `display.unit` (usage_percent, tokens, credits, dollars) |
| Auto check-in and calibration (PREVIEW, in testing) | On for All Time (Recommended); on for this project; off | `calibrate.auto` (on, off) |
| How much detail | Normal (Recommended); less verbose | `display.verbosity` (normal, less) |

Say plainly on the calibration card that it is a preview and in testing, and that it changes a model or effort only when a statistically significant difference is found (p < 0.05, at least 5 runs on each side).

Questions asked later, the first time they come up (each also offers this project / All Time):

| Question | Saved as |
|---|---|
| Compare with other models after a task? yes / always / never | `compare.after_task` (ask, on, off), `compare.models` |
| Show it as a chart? always / never / just this time | `visuals.mode` (ask, always, off) |
| Summary report after a task? | `report.summary` (on, off) |
| Open sessions and switch model/effort without asking? | `sessions.auto_open`, `sessions.auto_switch_model` (ask, on, off) |
| Run evaluation tests on its own, without asking? | `tests.auto` (ask, on, off) |
| Scheduled check-ins? | `checkin.interval` (off, or a number plus m, h, d, w or mo, for example 45m or 2w) |
| Tips on my usage? | `tips` (on, off) |
| Show advanced stats? | `display.advanced` (true, false) |
| Show the rough energy estimate? (optional, advanced) | `display.energy` (off, on); also shown by `--advanced`; always labelled rough |
| Where should logs go? | `logs.location` (home, project, or a folder path) |
| Which plan are you on? | `plan.name` (pro, max5, max20, team, enterprise, api, unknown) |

## All keys

`prefs.py list` prints every key, its value and where it came from ("this project", "All Time", "built-in"). Order: this project wins over All Time, All Time wins over built-in. `prefs.py reset KEY --scope ...` removes a saved value. `prefs.py where` prints the two folders.

## Older settings that still work

`tbr.py mode` and `tbr.py standards` keep their own saved values (mode default, reserve, `max_tier`, `stop_at_plan_pct`, `report_after_go`, `schedule_resume`, `apply_permissions`, `log_to`). When the user says "always make it go", run `tbr.py mode go` (add `--project` for this project only) and `prefs.py set make_it_go true` with the same scope.
