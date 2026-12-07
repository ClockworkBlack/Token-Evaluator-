# Token Budget Runner

Token Budget Runner is a skill for Claude. A skill is a folder of instructions and small helper scripts that Claude can use when you ask. This one lets you give Claude a budget (a cap on how much of your plan a task may use), then watches the spend and stops before the cap. When it stops, it leaves a checked note (a "handoff") so a fresh session can carry on with nothing lost. It also helps you pick the right model and effort level for each job, and shows how a finished task would have gone on other models. Numbers are shown as a percent of your plan by default, in plain English.

## Start in 3 steps

> **1. Get it.** In a terminal (Terminal on Mac, PowerShell on Windows):
> ```
> git clone https://github.com/ClockworkBlack/Token-Evaluator-.git
> cd Token-Evaluator-
> python3 install.py
> ```
> (On Windows, if `python3` is not found, use `python` or `py`.) It copies the skill into Claude Code and runs an offline check. At the end you should see a line ending in `0 failed`.
>
> **2. Ask.** Open Claude Code in any project and type: `Use the token-budget-runner skill. Make it go: <your task>`.
>
> **3. Answer 4 short questions** the first time (budget, how to show numbers, check-ins, how much detail). The first choice on each is the recommended one. Say "All Time" to keep an answer everywhere, or "this project" to keep it here.

Not using a terminal? Use the Claude desktop app, claude.ai or the phone app: see [docs/platforms.md](docs/platforms.md) for numbered steps for each one.

## What it does

| Feature | In plain English |
|---|---|
| Budget gate | You pick a budget first. Before every step it checks the spend. If the next step will not fit, it stops and writes the handoff. |
| Usage % by default | Amounts show as a percent of your plan window. Say "show tokens" or "show credits" to switch. Dollars appear only where they are real list prices. |
| Model and effort recommendations | For each step it names a model and an effort level (how hard the model thinks), matched to how risky the step is. |
| Model x effort evaluation | Runs the same task on every model at every effort and compares quality and cost. Use the built-in tasks or your own. |
| What-if comparison | After a task: "what if I had used a cheaper model?" Shows tokens, usage %, credits and time. A rough energy estimate is an optional advanced column (off by default; `--advanced` or `prefs.py set display.energy on`), always labelled as rough. |
| Charts with preview | Draws a chart and shows it to you first. It asks whether to save only after you have seen it. Three styles per chart; you can make your own. |
| Summary report | A short report: estimate against actual, per step. |
| Usage audit | Totals by project and checks that the numbers agree with each other. |
| Auto check-in and calibration (PREVIEW, in testing) | Reports progress every few minutes, hours or days. It suggests a model or effort change only when the difference is statistically real. This is a preview and may change. |
| Tips | Plain suggestions from your own recent usage. Turn them off any time. |
| One orchestrator with child sessions | One session plans and tracks. Other sessions do the steps. Each has a clear name such as `myapp · step 2 Tests · sonnet/medium`. |
| Change the budget on the fly | Raise or lower the cap in the middle of a task. It tells you whether the next step still fits. |
| Less verbose mode | Say "less verbose" for short answers. Warnings and stops are never dropped. |
| Session setup cards | Every time you load the skill in a session, it asks in cards: Interactive or Make It Go, your budget, how to show numbers, calibration and detail. It never picks for you. On the last card you choose how long your answers last: this session only (the default), this project, All Time, or never ask setup again. |
| Interactive | Plans first and waits for your go-ahead. Build choices come as cards built from the evaluation, each naming a model and effort. Steps that need another model open in named child sessions automatically. Every task ends with a report. |
| Make It Go | Hands-off mode, chosen by you in the first card. It asks nothing, picks the best model and effort from the evaluation, adds permission rules for its own scripts, opens and messages child sessions itself, and reports at the end. It cannot change Claude Code's own permission mode; you choose that. |
| New task, same session | Starting a different task asks the mode card again, unless you saved a mode. |
| Every task's report | Steps, usage, time estimated against actual, weekly % before and after, and the 5-hour window where your account reports one. |
| Fresh session to save tokens | When a very large context or a cold cache makes continuing cost more than starting over, it asks in cards: write a handover and open a fresh session, as a document, a memory file or an artifact page, saved where you choose (and kept as your default if you want). The current session tells you the new session's name, for example `my-app · resume 1 · csv merger · sonnet/medium`. |
| Closing error gaps | `report.py gaps` lists each measured error (failed tasks, estimate error, sample size, plan-% rounding) and how to close it toward 0%: script checks, golden sets, reviewers, human checks. `--scaffold DIR` writes a starter golden-set kit. |

## Settings you can save

Every setting can be saved two ways:

- **This project**: applies only in the project you are in.
- **All Time**: applies in every project, for as long as you use the skill.

This project wins over All Time. All Time wins over the built-in default.

The setup cards come back at every session load until you save an answer. To stop being asked, pick "Keep for this project" or "Keep for All Time" on the last card (or "Never ask setup again"). To be asked again: `python3 skill/token-budget-runner/scripts/tbr.py mode ask` and `tbr.py setup --ask-again`, or just tell Claude "ask me again".

```
python3 ~/.claude/skills/token-budget-runner/scripts/prefs.py list
python3 ~/.claude/skills/token-budget-runner/scripts/prefs.py set display.unit tokens --scope alltime
python3 ~/.claude/skills/token-budget-runner/scripts/prefs.py set display.unit usage_percent --scope project
```

You can also just tell Claude: "keep that for All Time". The full list of settings is in [the setup reference](skill/token-budget-runner/references/setup-and-prefs.md).

## Contents

| Path | What is there |
|---|---|
| `skill/token-budget-runner/` | The skill: `SKILL.md`, `scripts/` and `references/`. |
| `dist/token-budget-runner.skill` | The same skill as one file, for uploading in Claude settings. |
| `install.py` | One-command installer for Claude Code. |
| `docs/platforms.md` | Step by step for each Claude surface. |
| `docs/ideas.md` | Nifty ideas: ways to use it. |
| `docs/privacy.md` | Where your data goes (only to your own folders). |
| `RESULTS.md` | Test results. |
| `tests/` | The checks behind the results. |

`install.py` options: `--project DIR` (this project only), `--statusline` (records plan usage on every refresh), `--permissions` (lets the skill's own scripts run without asking). Running it again replaces the scripts and never touches your data.

## Results

Evaluation results are in [RESULTS.md](RESULTS.md).

## More

- [Platforms: step by step for desktop, web, phone and IDE](docs/platforms.md)
- [Nifty ideas](docs/ideas.md)
- [Privacy: where your data lives](docs/privacy.md)
