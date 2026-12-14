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
| Fresh session to save tokens | When a very large context or a cold cache makes continuing cost more than starting over, it asks in cards: write a handover and open a fresh session, as a document, a memory file or an artifact page, saved where you choose (and kept as your default if you want). The current session tells you the new session's name, for example `my-app · resume 1 · csv merger · sonnet/medium`. Alerts come on their own: WATCH at 100k tokens of context, SUGGEST when a fresh session saves at least 50k weighted tokens and 15% (your threshold). The check runs at every activation of the skill, even the first prompt (`handover.py start`), and always comes with a card: what to do about a fresh session (your saved default listed first), and, when one is worth a look, a card for the saving threshold (showing the current value and where it was set; 10%, 5% or any percent) and a second card for how long it lasts: just this session, this project and all related sessions, or All Time. In Make It Go there are no cards: when the check says SUGGEST, `handover.py auto` writes the handover and the session opens by itself, in the orchestrator, every child session and any session that runs sub-agents (a sub-agent returns the handover and its parent opens the session), URGENT at 200k or a 40% saving. They print after every `tbr.py gate` and `log`, and before every prompt with the hook (`handover.py hook --apply`, installed by Make It Go). Said once per level, again only when the level rises or the context grows 30k more; `handover.py snooze` for "continue here". |
| Closing error gaps | `report.py gaps` lists each measured error (failed tasks, estimate error, sample size, plan-% rounding) and how to close it toward 0%: script checks, golden sets, reviewers, human checks. `--scaffold DIR` writes a starter golden-set kit. |

## What we measured, and how the skill uses it

The skill ships with figures measured on a real account (full table in [RESULTS.md](RESULTS.md) section 12):

- **One weekly plan point was worth about $6 to $13 of list-price usage.** Until you give a plan reading (Settings > Usage), dollars are shown as a range of weekly percent and labelled ESTIMATED. Your first reading replaces it.
- **Plan readings are whole percents**, so a 1-point change can really be 0 to 2. The skill only trusts plan-% results for changes of 5 points or more.
- **Estimates start from real runs.** `evaluate.py estimate` uses measured cost and time for every model and effort that was run, instead of a guess. Cost estimates were within about 10% to 20% in both directions, so the budget gate uses the high figure.
- **Max effort cost 5 to 10 times Low; whether it gains accuracy depends on the task** (it raised the hard-ladder horizons but lost easy passes to timeouts and output-limit stops; (corrected 2026-12-11 per updates in repo/Update 1b corrections.md item 11; log: Update 3)). `prefs.py set x.eval.exclude_efforts max` leaves it out of every "all efforts" run.
- **Most settings passed nearly everything**, with 1 run each, so differences are not yet significant. A routing change needs a significant difference with at least 5 runs on each side. A harder test suite is being built for that.

Refresh the shipped figures after any new run with `python3 skill/token-budget-runner/scripts/evaluate.py priors --write`.

## Data it can read, and how to add the rest

Run `python3 ~/.claude/skills/token-budget-runner/scripts/token_counter.py sources` at any time. It lists every data source the skill can read on this computer (your Claude Code session logs, helper-agent logs, Codex logs, plan readings, your saved data and evaluation results) with counts and dates, and then what it cannot reach. Everything is read-only, stays on your computer, and is never uploaded or committed.

Three things are outside what a script can see. Here is how to add each one.

**1. Other computers.** Usage is logged on the computer where Claude Code ran.
- *Easiest:* on the other computer, install the skill (`python3 install.py`) and run `python3 ~/.claude/skills/token-budget-runner/scripts/token_counter.py --since 7d --by project`. Add the figures to the ones here.
- *Or copy the logs here:* the Claude folder is `~/.claude` on Mac and Linux, and `%USERPROFILE%\.claude` on Windows (or wherever `CLAUDE_CONFIG_DIR` points). Copy its `projects` folder to a private place, for example `~/other-pc/.claude/projects`, then run `token_counter.py --claude-dir ~/other-pc/.claude --since 7d --by project`. For Codex use `--codex-dir`.
- The logs contain your prompts, so copy them somewhere private and never into a repo. Run once per folder and add the totals; do not count the same session twice. Your plan percent already includes every computer, because the limit is shared: `token_counter.py limits --probe` reads it.

**2. Usage in the Claude apps and claude.ai chats.** These are not written to Claude Code's logs, but they use the same plan limit.
- Open Settings > Usage on claude.ai (or in the app) and read the plan percent there. In a Claude Code session on the web, `/usage` does not show it: it says "Plan usage isn't shown in this chat" and shows only what contributed to your usage (requests and sessions on that machine, top skills, subagents and MCP servers, approximate). In Claude Code on your own computer `/usage` may show the percent; if it does, either source works. Tell Claude the numbers, for example "weekly 37%, resets Thursday 9am" and the 5-hour figure if your account shows one.
- Claude records each reading with `units.py calibrate --percent 37 --window week` (or `--window 5h`). Those readings are how tokens become a percent of your plan. Anything worked out from a reading you typed is labelled ESTIMATED; a reading the skill took itself (`token_counter.py limits --probe`, or the status line from `python3 install.py --statusline`) is labelled MEASURED.
- Take a reading before and after a task and the report shows the change. Other sessions and apps move the number too, and the report says so.

**3. API or Console billing, and other people's usage.** The skill never logs in anywhere, so it cannot fetch these.
- Export a usage report from your Console (or ask your admin for one) as a CSV file. The menu names differ by account; look for Usage or Cost and an export button.
- Then run `python3 ~/.claude/skills/token-budget-runner/scripts/token_counter.py import export.csv --by model` (`--by date` or `--by both` also work), or give Claude the file path. It totals the tokens and shows the list price. The list price is the table price, not what you were billed.

  **The format it expects.** A CSV file with a header row, one row per model per day (or per workspace, key or hour; rows are added together). Print an example any time with `token_counter.py import --example`:

  ```
  usage_date,model,input_tokens,cache_write_tokens,cache_read_tokens,output_tokens
  2026-12-01,claude-sonnet-5-5,1200000,150000,8000000,310000
  2026-12-01,claude-opus-5-5,300000,40000,2500000,90000
  2026-12-02,claude-sonnet-5-5,900000,120000,6100000,250000
  ```

  It finds columns by the words in the header, so your file does not need these exact names. A header with `date`, `day` or `time` is the date. One with `model` is the model. For tokens: `output` or `completion` means output tokens; `cache` with `read` means cache reads; `cache` with `write` or `creat` means cache writes (add `1h` for one-hour writes); `input` or `prompt` means fresh input. Extra columns (workspace, key, cost) are ignored, and numbers with thousands separators (`"500,000"`) are fine.

  **If the headers are different.** Nothing is guessed silently. The importer prints which columns it used for what, and which it did not use. If it finds no token columns it stops and lists the headers it saw. Then name the columns yourself with `--map KIND=HEADER`, repeating it for each one. KIND is `date`, `model`, `input`, `output`, `cache_read`, `cache_write` or `cache_write_1h`:

  ```
  token_counter.py import export.csv --map model=Engine --map input="Prompt volume" --map output="Reply volume"
  ```

  A mapped column replaces the automatic guess for that kind. Or paste the header line to Claude and ask it to work out the command. I have not seen a real Console export: this was tested on files in the format above and on a file with unrelated header names, and the Console menu names in this README are hedged because they differ between accounts. If your export does not import cleanly, send Claude the header line (not your data) and it will give you the exact `--map` command.
- API usage is billed separately from your plan, so it does not move your plan percent. Someone else's usage is only visible if they or your admin export it.

## Session tools

When the skill runs inside Claude Code with session tools available, it uses them itself instead of asking you to do things by hand:

| What | Tool | Used for |
|---|---|---|
| See your sessions | `list_sessions`, `get_session` | Track child sessions; confirm the model and effort a session ran on (configured model against the model actually served) |
| Read a session | `list_events`, `get_event` | Read a child's progress and results without opening it |
| Open one | `create_session` | Open a child or a fresh session with a name, model, effort and tags (`orchestrate.py session-call --step N` prints the exact arguments) |
| Talk to one | `send_message` | Steer a child session |
| Name and tag | `set_session_title`, `set_session_tags` | Keep sessions findable |
| Come back later | `send_later` | One timer per batch; it never polls |

Make It Go adds permission rules for all of these to your project's `.claude/settings.json`, along with the skill's own scripts. It never allows interrupting or archiving a session. In Interactive you are asked as usual; `tbr.py permissions --apply --sessions read` (or `all`) allows them ahead of time. No setting can approve prompts that Claude Code itself owns: for those, choose the permission mode yourself (for example auto-accept) in Claude Code.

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
| `install.py` | One-command installer for Claude Code (skill plus the prompt hook). |
| `tools/build_dist.py` | Builds `dist/token-budget-runner.skill`, the plugin in `plugin/token-budget-runner/` and `.claude-plugin/marketplace.json` from `skill/`. Run it after any change. |
| `docs/platforms.md` | Step by step for each Claude surface. |
| `docs/ideas.md` | Nifty ideas: ways to use it. |
| `docs/privacy.md` | Where your data goes (only to your own folders). |
| `RESULTS.md` | Test results. |
| `tests/` | The checks behind the results. |

`install.py` options: the prompt hook (fresh-session alerts and setup-card reminders before every prompt) is installed by default, `--no-hook` skips it; `--project DIR` (this project only), `--statusline` (records plan usage on every refresh), `--permissions` (lets the skill's own scripts run without asking). Running it again replaces the scripts and never touches your data.

## Results

Evaluation results are in [RESULTS.md](RESULTS.md).

## More

- [Platforms: step by step for desktop, web, phone and IDE](docs/platforms.md)
- [Nifty ideas](docs/ideas.md)
- [Privacy: where your data lives](docs/privacy.md)


## Getting the prompt hook with the skill

The hook prints a reminder before a prompt only when the setup cards are due or a fresh session would pay, and stays silent otherwise. Three ways to have it, from most to least automatic:

1. **As a plugin (always on, nothing to edit).** `/plugin marketplace add ClockworkBlack/Token-Evaluator-`, then `/plugin install token-budget-runner@token-evaluator`. The plugin carries the skill and its `hooks/hooks.json`, so the hook fires in every session. Claude Code has no documented install from a zip, so the plugin comes from this repo (or a marketplace you host). In cloud sessions, add the plugin to your claude.ai account first (claude.ai/customize/plugins).
2. **`python3 install.py`.** Installs the skill and writes the hook to your user settings (`--project DIR` for one project, `--no-hook` to skip).
3. **The `.skill` file alone.** The skill's own header carries the hook, but Claude Code runs a skill's hooks only after the skill is invoked, so it cannot fire before the first prompt. For always-on, use 1 or 2, or answer the Reminders card at setup, or `handover.py hook --apply`.

Measured in a cloud session (not assumed): a skill's frontmatter hook runs there once the skill is invoked, and it did on every later tool call; `${CLAUDE_SKILL_DIR}` was empty inside the hook command, both as a placeholder and as an environment variable, so the hook finds the skill itself. It looks in `$HOME/.claude/skills/token-budget-runner`, `$HOME/.claude/skills/synced/*/token-budget-runner` (the synced install, which is where claude.ai puts it) and `$CLAUDE_PROJECT_DIR/.claude/skills/token-budget-runner`, and prints nothing if none has the skill. `HOME` and `CLAUDE_PROJECT_DIR` were set. Still unverified: whether plugin hooks (`hooks/hooks.json`) run in cloud sessions, which needs the plugin added to a claude.ai account.

## Clutter: archive old chats after a handover

When a handover opens a new session, link both ends (`handover.py link --session-id NEW --from-session-id OLD`). `handover.py cleanup` then lists the old chats that have a finished handover and a new session. Cards offer: archive them all, pick which, not now, or never ask, then keep or delete their handover files. The archive uses the `archive_session` tool after a `get_session` check (not the current session, idle for 6 hours or more, `handover.cleanup_hours`). Archiving needs your yes, in Make It Go too, unless you turn on auto-archive in the setup card "Old chats" (`handover.auto_archive on`): then the new session archives the old chat by itself once it is running and the old one has been idle 10 minutes (`handover.auto_archive_idle_min`). Handover files are never deleted automatically. Archived chats can be unarchived. The skill cannot delete a chat (no such tool); delete from the app. `tbr.py begin` mentions waiting cleanups at load; `handover.cleanup off` stops that.
