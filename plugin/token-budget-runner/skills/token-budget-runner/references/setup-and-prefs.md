# Setup cards and saved defaults

Read this at every session load, or when the user asks to change a default.

## When to ask

- At every session load, run `tbr.py setup` and ask what it prints, as cards. Claude never picks for the user.
- A card is skipped only when the user saved an answer for it ("this project" or "All Time" in `prefs.py list`, or a saved mode in `tbr.py mode`), and the whole set is skipped only after "Never ask setup again" (`session.ask_setup` never).
- Make It Go (chosen in the card, saved with `tbr.py mode go`, or `make_it_go` true): after the cards, ask nothing more. Use the saved defaults, else the built-in ones.
- Ask all the unanswered cards at once, then the "Keep these answers for later?" card.
- A new task in the same session (the user starts a different task, or commands one) with no saved mode: run `tbr.py setup --new-task` and ask its two cards, the mode card and the keep card.

## The mode card

| Option | What it does |
|---|---|
| Interactive (Recommended) | Plan and estimate first, wait for the go-ahead. Build decisions come as cards whose options come from the evaluation, each naming a model and an effort. Steps needing another tier open in named child sessions automatically. Report and summary after every task. |
| Make It Go | No questions. Best default model and effort per step from the evaluation; useful tests run without asking; questions get the recommended option (recorded); allow rules for the skill's own scripts are added to the project's `.claude/settings.json`; child sessions open and switch automatically and the orchestrator reads and messages them all. Report after every task. It cannot change Claude Code's own permission mode: the user chooses that (auto-accept or bypass permissions). |

Saved as the mode default (`tbr.py mode interactive|go`, `--project` for this project). The old names `project` and `skip` still work and mean Interactive and Make It Go. Opening child sessions follows the mode unless the user saved `sessions.auto_open off`.

## Every task's report

Both modes end every task with `tbr.py report`: per-step estimate against actual, usage in the user's unit, time estimated against actual, plan usage (weekly % before, after and change; the 5-hour window, or "5-hour: not reported by this account"). Each figure is labelled MEASURED or ESTIMATED; other sessions on the account move plan % too. With `x.gaps.after_task on`, `report.py gaps` follows it.

## How to ask

- Where the surface has a question tool (AskUserQuestion in Claude Code), ask one call with up to 4 questions. Each option is a short label plus one plain line. The recommended option is first and ends in "(Recommended)". Five cards plus the keep card take two calls.
- Where it has none (some app surfaces), ask a short numbered list the user can answer in one line, such as "1a 2a 3b 4a".
- The "Keep these answers for later?" card: Ask me again next session (default), Keep for this project, Keep for All Time, Never ask setup again. Write "All Time" with a capital A and T, every time.
- Save with `tbr.py setup --apply --scope project|alltime ...` (it writes the mode and the prefs together), or one key at a time with `prefs.py set KEY VALUE --scope project|alltime`.
- Back to being asked: `tbr.py mode ask` and `tbr.py setup --ask-again`.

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
| Ask the setup cards at every session load? | `session.ask_setup` (always, never) |
| Start a fresh session when it saves tokens? Handover format and location? | `handover.suggest` (on, off), `handover.min_percent` (default 25: the saving, as a share of the cost of continuing, that triggers SUGGEST; for example 10 or 5) and `handover.min_tokens` (default 50000, a floor so tiny savings never trigger), `handover.action` (ask, open, write, off), `handover.format` (ask, document, memory, artifact), `handover.location` (ask, task, project, alltime, memory, or a folder path) |
| Show advanced stats? | `display.advanced` (true, false) |
| Show the rough energy estimate? (optional, advanced) | `display.energy` (off, on); also shown by `--advanced`; always labelled rough |
| Where should logs go? | `logs.location` (home, project, or a folder path) |
| Which plan are you on? | `plan.name` (pro, max5, max20, team, enterprise, api, unknown) |
| Show ways to close error gaps after a task? | `x.gaps.after_task` (on, off); golden-kit defaults `x.gaps.golden.models`, `x.gaps.golden.efforts`, `x.gaps.golden.reps` |

## All keys

`prefs.py list` prints every key, its value and where it came from ("this project", "All Time", "built-in"). Order: this project wins over All Time, All Time wins over built-in. `prefs.py reset KEY --scope ...` removes a saved value. `prefs.py where` prints the two folders.

## Older settings that still work

`tbr.py mode` and `tbr.py standards` keep their own saved values (mode default, reserve, `max_tier`, `stop_at_plan_pct`, `report_after_go`, `schedule_resume`, `apply_permissions`, `log_to`). When the user says "always make it go", run `tbr.py mode go` (add `--project` for this project only) and `prefs.py set make_it_go true` with the same scope.

## Switching mode at any point

`tbr.py switch go|interactive [--scope session|project|alltime]`. Session scope (default) changes only the running task; project and All Time also save the default mode (and `make_it_go`) so later tasks start in it without cards. Nothing is re-asked: saved budget, unit, reserve, max_tier and stop_at_plan_pct are used.

## Making sure the cards run

`tbr.py setup --due` prints DUE (exit 4) or NOT_DUE. It is DUE when this session has not recorded the cards as asked (`tbr.py setup --done`, or any `--apply`), something is unanswered, and the user did not choose "never ask". State is per session id in `setup-asked.json` in the All Time folder, so every new session is due again. With the prompt hook installed (`handover.py hook --apply`, or the Reminders card), `tbr.py setup --due --hook` runs before every prompt and prints a reminder while the cards are due. `tbr.py init` prints a WARNING when they were not recorded, and a NOTE when a second task starts with no saved mode. `session.hook no` (saved by "No, and do not ask again") stops the Reminders card.
