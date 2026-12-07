---
name: token-budget-runner
description: "Run any task inside a token or plan-usage budget in Claude Code or the Claude apps: measure usage and show it as usage % (or tokens or credits), estimate cost and time, pick model and effort for itself and every subagent, stop before the limit with a checked handoff, resume after a reset, and run one orchestrator session with named child sessions. After a task: summary report, model comparison on other models and efforts and charts with previews. Evaluates every model and effort on built-in or custom tasks, with check-ins and calibration (preview). Asks Interactive or Make It Go in a card at every session load and new task, never choosing for you, unless you save a choice. Offers a fresh named session with a handover when that saves tokens. Plans to close error gaps toward 0%. Use whenever a budget, usage limit, usage %, token count, credits, handoff, resume, model or effort choice, model comparison, chart, check-in, usage audit, 'make it go', or token evaluation comes up."
allowed-tools: Bash(python3 */token-budget-runner/scripts/*) Bash(python3 -I */token-budget-runner/scripts/*) Read Glob Grep
hooks:
  UserPromptSubmit:
    - hooks:
        - type: command
          command: 'for d in "$CLAUDE_SKILL_DIR" "$HOME"/.claude/skills/token-budget-runner "$HOME"/.claude/skills/synced/*/token-budget-runner "$CLAUDE_PROJECT_DIR"/.claude/skills/token-budget-runner; do [ -f "$d/scripts/handover.py" ] && { python3 "$d/scripts/handover.py" alert --hook 2>/dev/null; break; }; done; true'
---

# Token Budget Runner

**FIRST ACTION on every load, before anything else, even when the user's message already holds a task:**

!`python3 ${CLAUDE_SKILL_DIR}/scripts/tbr.py begin`

That command prints the preflight, the setup cards (when due) and the fresh-session check as one ordered list. Ask every card it prints, as cards, in that order, and only then work on the task. If the line above did not run or printed nothing, run `tbr.py begin` from this skill's scripts folder yourself. **Every call of the skill is an activation, not only the first:** `/token-budget-runner` typed anywhere in a message (at the end, with other text, mid-session) means run `tbr.py begin` again and ask what it prints; never read it as a mere mention of the skill's name. The sections below explain each part.

Scripts do the measuring, arithmetic and checking; you answer one routing question per step. All state lives in files, and every `tbr.py` command checkpoints them, so a stop at any moment loses at most the step in progress.

`$S` below is the `scripts` folder in this skill's base directory. It is shorthand for this document only: in a command, write the path out in full (`python3 /full/path/scripts/tbr.py ...`). An unattended run refuses any command that sets a shell variable such as `S=...`. The scripts need Python 3.8+ and nothing else. Every script has `--help`; most take `--json`, `--advanced` and `--less`.

| Script | Does |
|---|---|
| `handover.py` | preflight at every load (plan usage % + context), fresh-session handover, and `handover.py cleanup` (archive old chats after a handover, by cards or automatically, only when nothing is running in them and they are idle) |
| `tbr.py` | task folder, mode switch at any point (`switch go`), ledger, budget gate, estimate, checks, handoff seal, resume brief and schedule, mode, standards, permissions, report |
| `token_counter.py` | measured tokens from Claude Code's logs by span, project, model, effort or session; plan readings; context size; `sources` lists every data source it can reach and what it cannot |
| `statusline_logger.py` | status line that records plan usage %, reset times and effort |
| `prefs.py` | saved defaults: this project or All Time |
| `units.py` | shows any figure as usage %, tokens, credits or dollars |
| `stats.py` | significance tests: nothing changes without one |
| `evaluate.py` | runs every model x effort on built-in or custom tasks |
| `evaluator.py` | what a plan point is worth, monthly benchmarks (EVALUATOR.md) |
| `report.py` | what-if, summary, tips, credits, time estimate, usage audit |
| `charts.py` | charts: 1 default + 2 alternates per function, previews, custom charts |
| `orchestrate.py` | child session names, briefs, auto-open, wait timers, check-ins, live budget |
| `handover.py` | a fresh session to save tokens: is it worth it, handover as document, memory or artifact, where it goes, the new session's name |
| `selftest.py` | offline checks of all the scripts |

Longer detail is in `references/`: setup-and-prefs.md, measuring.md, routing.md, handoff-resume.md, orchestration.md, after-task.md, platforms.md. Read one only when its topic comes up.

## Where your data lives

Always in the user's own folders, never in the skill folder or the skill repo. All Time data: `$TBR_HOME`, else `~/.claude/token-budget-runner/`. This project's data: `<project>/.tbr/`, which writes its own `.gitignore` so it is never committed or pushed back to anyone's repo (friends who clone the skill keep their data local). `logs.location` picks home, project or a folder the user names. `prefs.py where` prints the folders.

## Start: session setup cards (asked at every session load)

**Every question to the user is a card**: one AskUserQuestion call (up to 4 questions; a second call for more), the recommended option first and labelled, and Other for a typed answer. A numbered list answered in one line only where the surface has no cards. No free-text questions: not for the budget, a scope, a keep-or-not, a chart, a model switch, a verdict, a missing /usage reading or a fresh session. A question only the user can answer still goes as a card. Questions that no script prints cards for come from `tbr.py cards TOPIC` (reading, import, scope, verdict, chart, switch, plan, keep); a missing data reading, an export to import, a scope, a verdict, a chart choice or a model switch are asked that way, never as prose. Make It Go asks none.

Never choose the mode or any setup answer for the user. Every time this skill loads in a session:

0. **Preflight, before any card and before the first prompt is worked on:** run `handover.py preflight`. It reads MEASURED plan usage % (weekly and 5-hour; a reading over 6 hours old is ignored) and context size, and prints one of: `OK` (start here); `PLAN_TIGHT` (usage at or above `handover.plan_warn_pct`, default 75%: say so in one line, route lean); `FRESH_NOW` (the context is large: a fresh named session would save more than the threshold); `WAIT_FOR_RESET` (usage at or above `stop_at_plan_pct`: a new session shares the same plan limit and will not help, so write the handover and resume after the reset with `tbr.py schedule`); `NO_READING` (usage unknown: `--probe` takes one small reading). On FRESH_NOW or WAIT_FOR_RESET, Make It Go (or a saved choice) acts at once with `handover.py write --auto`; Interactive asks ONE card first, before the setup cards. `handover.preflight off` turns it off. **Depth:** the first line also carries the session's depth (the platform refuses `create_session`, scheduled tasks and reminders at depth 8, a platform rule you cannot change; archiving old sessions does not lower it). Run `get_session` with no id once, read its depth and record it: `handover.py depth --set N`; else it is ESTIMATED from the handovers opened here, or unknown. `DEPTH_LIMIT` (at the limit): say plainly, before any work, that the user must start the next session themselves (a session they start has depth 0); write the handover with `handover.py write --auto --notes -` and give its name and prompt; never call `create_session`, set a reminder or schedule a task. Within two levels of the limit the line says FAN OUT: do not chain, see section 10.
1. Run `tbr.py setup`. It prints exactly which cards to ask now (and `tbr.py setup --json` the same as data):
   - the mode card (Interactive or Make It Go), then budget, show numbers as, auto check-in and calibration (PREVIEW, in testing), and how much detail; then one last card, "Keep these answers for later?";
   - a card is left out only when the user already saved an answer for it (this project or All Time), and the whole set is left out only when they chose "Never ask setup again".
2. Ask them as cards: one AskUserQuestion call with up to 4 questions where the surface has it (a second call for the rest), otherwise a short numbered list answered in one line. Put the recommended option first, but never answer for the user. The user's own words in this session still win: "make it go" means Make It Go, "plan it first" means Interactive, and they answer those cards.
   The cards are enforced, not just remembered: `tbr.py setup --due` says DUE until they are recorded for this session; the prompt hook prints a reminder before every prompt while they are due; `tbr.py init` warns when they were skipped, and notes a second task that never got `setup --new-task`. Record them with `tbr.py setup --done` after asking (`--apply` records it too). One more card, Reminders, offers to install that hook (this project, all projects, or no) while it is missing: `tbr.py setup --apply --hook-choice project|user|no`.
3. The last card decides how long the answers last:

| Answer | What you run |
|---|---|
| Ask me again next session (the default) | Nothing is saved. Pass the mode to `tbr.py init --mode ...`; the others apply to this session only. |
| Keep for this project | `tbr.py setup --apply --scope project --mode ... --budget ... --unit ... --calibrate ... --verbosity ...` |
| Keep for All Time (capital A and T, always) | The same with `--scope alltime` |
| Never ask setup again | The same, plus `--never-ask`: no cards in any session, saved choices else built-in defaults (mode: Interactive) |

4. Going back is always one sentence away: "ask me again" runs `tbr.py mode ask` and `tbr.py setup --ask-again`. A single saved answer changes with `prefs.py set KEY VALUE --scope project|alltime`. `tbr.py mode` alone prints `ASK ...` (never decide), `DEFAULT go|interactive` (the user chose to stop being asked: use it without asking and say in one line which mode runs and how to be asked again), or says the user chose never to be asked.
5. **Switch at any point.** "Make it go" / "go from here" / "stop asking" said mid-session, mid-task or mid-project means switch now, with the saved settings and no cards: `tbr.py switch go` (this task only), `--scope project` or `--scope alltime` to keep it for later tasks. It keeps the plan, ledger and finished steps, adds the allow rules and prompt hook, runs `orchestrate.py spawn-plan` and `permissions-carry` for the remaining steps and prints OPEN_NOW or not for each. Then open one child session per step at the model and effort its plan row names (`orchestrate.py session-call`), and give every subagent that task's model and effort from the same plan; no plan yet: estimate and write it first. `tbr.py switch interactive` goes back. Budget, reserve, `max_tier` and `stop_at_plan_pct` stay the saved ones.
6. "Always make it go" / "always plan it first": `tbr.py setup --apply --scope project|alltime --mode go|interactive` (ask which scope as a card: `tbr.py cards scope`), plus `prefs.py set make_it_go true` for Make It Go.
7. Once per session, after the cards, run `token_counter.py sources` and tell the user in 3 lines what data the skill can read here and what it cannot reach (other computers, app and claude.ai chat usage, Console billing), with how to add each (`--claude-dir`, a plan reading from Settings > Usage with `units.py calibrate` (in a cloud session `/usage` shows only a breakdown, not the percent), `token_counter.py import FILE.csv`, with `--map KIND=HEADER` if the headers differ). Everything it reads stays on their computer; never upload or commit it. Ask for a /usage reading or an export when a decision needs data from an unreachable source.
8. **Fresh-session check, at every activation, even the first prompt (a card, every time):** run `handover.py start` right after the cards and before any work. It prints one line (MEASURED context, ESTIMATED saving, the threshold in force and who set it) and, in Interactive, names the cards to ask in one AskUserQuestion call. When a fresh session would save tokens (SUGGEST or URGENT): (a) what to do (write the handover and open a fresh session, write only, continue here, stop suggesting), with a saved answer listed first as your saved default but still asked; (b) the saving threshold: keep the current one (shown with its value and where it was set: built-in 25% and 50,000 tokens, this project, All Time or this session), 10%, 5%, or Other for any percent; (c) how long it lasts: just this session, this project (all related sessions), or All Time. When it would not pay, one card still comes up (continue here first, start a fresh session anyway, change the threshold, stop asking at every start; `handover.always_card off` makes that one quiet). Apply with `handover.py threshold --percent P --scope session|project|alltime`, run `handover.py start` again, then the handover cards (section 7b). **Chat, Cowork and the apps (no session log):** the check normally reads Claude Code's session logs, which these surfaces do not have, so it used to answer NO with nothing to compare. Now, when `handover.py check`/`start` says the context is unknown, record it first: `handover.py context --pct P` (the context or usage indicator in the app), or `--tokens N`, or `--chars N` (characters in the conversation so far, tool output included; about 3.5 per token), optionally `--requests R`; then run `start` again. Figures are labelled ESTIMATED and the reading is used for 6 hours, so repeat it every few replies and before each stop decision. A session that cannot call `create_session` (chat) writes the handover (`handover.py write --auto`) and gives the user the name and prompt to paste into a new chat. With no shell at all, apply the same rule by hand: suggest a fresh session at the saved fill % (default 30%) of the window. **Make It Go asks none of these**: on SUGGEST run `handover.py auto` (writes the handover with saved answers, prints the create_session call), open the session, tell the user its name and stop work there. This holds in every instance: the orchestrator, every child session, and any session that runs sub-agents (section 10).
9. **Make It Go** (chosen by the user, now or saved) skips every question after the cards and uses saved defaults, else built-in ones. Card wording and every key: references/setup-and-prefs.md.

- **Interactive**: `tbr.py init "<name>" --mode interactive --probe`, estimate and route (sections 3 and 4), write the plan (5), show the plan table, the total against the budget in the user's unit, the time estimate and the plan reading. Wait for a go-ahead; record changes with `tbr.py decision`. Ask every build decision as a card whose options come from the evaluation (`evaluate.py route`, `defaults/routing.json`, `report.py whatif`), each naming a model and an effort, recommended first. Steps that need another tier run in child sessions opened at that model and effort without asking and named as in section 10 (`decide-open` returns OPEN_NOW unless the user saved auto-open off). Then run the steps (6). The report and summary (11) are mandatory for every task.
- **Make It Go**: `tbr.py init "<name>" --mode go --probe`, then run without questions. The best default model and effort per step comes from `defaults/routing.json`; run useful tests without asking; give every question the recommended option and record it with `tbr.py decision` (a question only the user can answer goes under Open questions with the assumption you made). Init adds allow rules for the skill's own scripts to the project's `.claude/settings.json`; run the `fewer-permission-prompts` skill too if listed. Child sessions open and switch without asking, and this orchestrator session reads and messages all of them (section 10). It cannot change Claude Code's own permission mode or approve prompts outside those rules: say so once, in one line. Budget, reserve, `max_tier` and `stop_at_plan_pct` come from `tbr.py standards`. Every task ends with the report unless the user saved `report_after_go never`.

**A new task in the same session.** When the user starts a different task, or gives a command for one, and the mode was not saved, run `tbr.py setup --new-task` and ask its two cards (mode, then keep). A saved mode runs without asking.

**Every task's report** (both modes, `tbr.py report`): steps with estimate against actual, usage in the user's unit, time estimated against actual, and plan usage: weekly % before, after and change, plus the 5-hour window, or "5-hour: not reported by this account". Label each figure MEASURED or ESTIMATED. Other sessions on the account move these numbers too: say so.

Change standards with `tbr.py standards --set key=value` (add `--project` for this project).

## 0. Size the job first

Each request re-reads the whole context. Measured on one task (three CSV files merged; Sonnet medium; all correct):

| How it was run | Requests | Tokens |
|---|---|---|
| plainly, no skill | 3 | 81k |
| light mode | 4 to 5 | 128k to 168k |
| full mode, no stop | 13 | 474k |
| full mode, two stops, two resumes | 32 | 1,357k |

- **Light mode** (default for small work): the high estimate is under 25% of the budget left, nothing is tier C or D, and no reset is near. `tbr.py init`, route (section 4), do the work, one `tbr.py check`, then `token_counter.py session --spent`; report its line plus the one further request it names. No plan, ledger or handoff.
- **Full mode**: anything larger, any tier C or D step, or any task that may cross a reset. Follow every section.

## 1. Measure, don't guess

Label every figure `MEASURED (source)` or `ESTIMATED`, whatever unit it is shown in.

- Claude Code: `token_counter.py session` (spend), `token_counter.py limits --probe` (plan reading and reset). Apps and subagents: the `explain-usage` skill if listed, else ask for a /usage or Settings > Usage reading as a card (`tbr.py cards reading`). Detail: references/measuring.md.
- Other sessions share the same plan limit. Gate on the plan-wide reading, not this session's spend alone.
- Weighted tokens of different models do not add up; use `token_counter.py --cost` to compare or total across models.

**Units.** Show usage % of the plan window by default (`display.unit`). `units.py show --tokens N` (or `--usd X`, `--usage-json '{...}'`) gives any figure in the user's unit; tokens or credits on request. Dollars only where it truly is a list price, or when the user picked dollars. With no calibration, a dollar figure is shown as a weekly-% range from `defaults/measured.json` (about 6.4 to 12.6 dollars per point, one account), labelled ESTIMATED; plan readings are whole percents, so trust a plan-% change only at 5 points or more. Wherever a figure is per plan point (dollars per point), also show tokens per point and % per point. With no calibration yet it shows tokens and says so; `units.py calibrate --percent P --window 5h|week` adds a reading. Credits to buy: `report.py credits --estimate-tokens N --model ID`. Advanced stats (raw tokens, cache split, weights, ranges) only with `--advanced` or `display.advanced true`.

## 2. Start and the budget gate

```
python3 $S/tbr.py init "<task name>" <<'EOF'
<the user's request, verbatim>
EOF
```

The budget is chosen before any work. If the request names none and `budget.default` is not saved, run `tbr.py budget`, show its explanation and ask it as a card. "Just use normal amount" is listed first and is the default: `tbr.py budget normal` (the plan's high total plus the reserve; before a plan, the median of past tasks). Any amount in any unit: `tbr.py budget 3%`, `tbr.py budget 20 usd`, `tbr.py budget 500k tokens`. It prints the other units, labelled ESTIMATED, and the gate uses it. `--default` (with `--project`) keeps it for later tasks.

Change it any time, mid-task: `tbr.py budget <amount>` or `orchestrate.py budget-live --root R --amount X` (or `--normal`), which also says whether the next step still fits.

## 3. Estimate (arithmetic)

`cost = T x C + G x T(T+1)/2 + T x O`: T requests, C context now, G growth per request, O output per request.

- Claude Code: `tbr.py estimate --turns T --from claude` (MEASURED inputs). Elsewhere `--usage` with two explain-usage snapshots, `--context C`, or `--context-chars`.
- A step that will read or write a lot: add `--growth` and `--output` (references/measuring.md).
- T is the one judgment: predict it with Sonnet or stronger; a Haiku session doubles its figure.
- Show the time beside every estimate: `report.py eta --turns T --model ID --effort E`. Show credits where the user will act on it.
- The estimate learns from 3 or more finished steps and says so. Measured evaluation costs ship in `defaults/run-costs.json` (`evaluate.py priors --write` refreshes them); measured estimate error was about +15% (final, 124 runs) and 20% below in an earlier subset, so quote ranges and gate on `high`. Details: `defaults/measured.json`, RESULTS.md section 12.

## 4. Route each step: model and effort

Every recommendation names both model and effort. Take the first rule that fits; if two fit, take the higher tier.

1. **D**: a mistake would be irreversible or costly and nothing later would catch it: deleting or overwriting data without a backup; publishing or deploying outside the team; payments; live systems; legal, medical or financial conclusions. Also the final check of such output.
2. **C**: later steps build on it and no test can confirm it: plans, architecture, schemas; a root cause without a reproducing test; conclusions nothing later re-derives.
3. **B**: work a test, review or the user will check: code with tests; drafts, summaries, documentation; research; the handoff.
4. **A**: mechanical work a script verifies: searching, extracting, converting, counting; running tests.

| Tier | Model (Claude Code alias) | Effort |
|---|---|---|
| A | haiku | low |
| B | sonnet | medium |
| C | opus | high |
| D | the strongest available: fable, else opus | xhigh |

| Job | Model / effort |
|---|---|
| Planning, architecture | opus / high (C) |
| Writing the handoff | sonnet / medium (B) |
| Resumed session | the NEEDS tier of the remaining steps; with subagents, usually sonnet / medium |
| Orchestrator session | sonnet / medium when children plan; opus / high when it plans |
| Review of tier B work | sonnet / medium, not the author's session |
| Final independent review of tier D output | fable / xhigh, else opus / xhigh |
| Predicting request counts | sonnet / medium or stronger, never haiku |

- Defaults come from `skill/token-budget-runner/defaults/routing.json`, which `tbr.py` and `evaluate.py` read. It is built from the full model x effort evaluation in `tests/eval-mass/`, and each result is labelled with its sample size. Quote only what is there; do not invent numbers. With no row for a task type, use the tables above.
- Change a choice only when `stats.py compare` finds p < 0.05 with n >= 5 per side. Otherwise say "no significant difference yet (n=...)".
- Subagents: pass `model` and `effort` on every Agent call. Confirm what ran with `token_counter.py --since 15m --by model` and `--by effort`.
- Yourself: a session can't change its own model or effort. It needs the highest tier it does itself. Below it: ask the user to switch (`/model`, `/effort`) as a card, or, with `sessions.auto_switch_model` on, open a fresh session at that tier from a sealed handoff without asking. Nobody there: do only steps at or below your tier.
- A step that fails its check goes up one tier, once. Tier B work fully checked by a test may start at haiku/low.
- Before computing from data or configuration, read the documentation beside it and use its definitions. Put that sentence in every subagent brief. Evidence: references/routing.md.
- Subagents write results to files and return the path plus at most 5 lines. Round only in final outputs.

## 5. Plan (once, before any stop decision; save as handoff/PLAN.md)

```
BUDGET <amount + unit> | RESERVE <10% unless the user said otherwise> | SPEND SOURCE <how measured>
SESSION <model/effort> | NEEDS <highest tier done in-session>
# | step | tier | model/effort | est high | time | done when
0 | setup | - | - | <2 requests> | - | request.md saved
1 | ... | A | haiku/low | 140k | 2 min | row-count check passes
TOTAL <sum of highs, also in the user's unit> | FITS yes, or no (handoff after step n)
```

Take each `est high` from `tbr.py estimate`, not from a feel for the step. Then `tbr.py plan` (gate G1); fix what it lists.

## 6. Each step

Where the work is a script, chain the step in one Bash call (`tbr.py gate ... && <work> && tbr.py check ... && tbr.py log ...`).

1. `tbr.py gate --budget B --spent auto --turns T --step N` (elsewhere `--spent S --next <high> --step N`). Exit 3 means STOP: go to 7.
2. Do the step, or spawn its subagent or child session (section 10).
3. `tbr.py check N -- <done-when command>`. The check must be able to fail on a wrong result.
4. `tbr.py log N done "MEASURED|ESTIMATED <spend>" <files>`.
5. Anything the user says mid-task that changes the work: `tbr.py decision`, verbatim, then follow it.
6. Fresh-session alerts come on their own: `tbr.py gate` and `tbr.py log` print one `ALERT` line when the context is large or a fresh session would pay, and Make It Go init installs a prompt hook that does the same before every prompt (Interactive: offer it once, `handover.py hook --apply`; `--remove` undoes it). Levels: WATCH (window 25% full), SUGGEST (window 30% full, or a saving of 25% and 50k weighted tokens; settable: `handover.py threshold --context-pct 30 --window 1000000 --auto-pct 25 --scope project|alltime`), URGENT (window past the auto-session %, or a 40%+ saving). A level is said once, again only when it rises or the window fills 5% more. Act on an ALERT at the next step boundary (section 7b); the user saying "continue here" is `handover.py snooze`. `handover.py check` gives the full numbers any time.

## 7b. A fresh session to save tokens

Each request re-reads the whole session, so a very large context or a cold cache makes every later request costlier. When `handover.py check` says SUGGEST:

1. Ask `handover.py cards` as cards (one AskUserQuestion call; never answer for the user): start a fresh session? (write the handover and open it / write only / no / no and stop suggesting), then what it should be (handover document / memory file / artifact page), then where it goes (this task's handoff folder / this project's private `.tbr` / All Time folder / Claude's memory folder / Other: any folder you type), then "keep these answers": ask me again (default) / this project / All Time. A card is left out when its answer is saved (`handover.action`, `handover.format`, `handover.location`; `handover.suggest off` stops the suggestion).
2. Write the previous session's notes (done, in progress, next action, open questions, things to avoid), then `handover.py write --format F --where W [--keep project|alltime] --notes -`. In Make It Go, ask nothing: `handover.py write --auto --notes -` (saved answers, else a document in the task folder).
3. **Tell the user the name of the new session**, printed as `NEW SESSION NAME`, and where the file is. Name format: `<project> · resume N · <task> · <model>/<effort>`; model and effort follow the highest tier of the remaining steps (default sonnet/medium).
4. Open it when the answer was "open" (or `handover.action open`): `create_session` with the name as title, that model and effort, and the prompt. A new cloud session starts from a fresh clone, so use the embedded prompt (`--json`: `prompt_embedded`) unless the file is pushed. In a terminal: `claude --model M --effort E "<prompt>"`. In an app: tell the user the name and give the prompt to paste. Then `handover.py link --session-id NEW_ID --from-session-id THIS_ID` (`get_session` with no id gives this session's id), so the old chat can be archived later. At the depth limit there is no "open" option: give the user the name and prompt to start themselves. Within two levels of it, the new session is told to be an ORCHESTRATOR (section 10) instead of handing over again.
5. **Clutter.** `handover.py cleanup` lists old chats that have a finished handover and a new session. Ask `handover.py cleanup --cards --json` as cards (archive them all, pick which, not now, never ask; and whether to delete their handover files). Archiving needs the user's yes, in every mode including Make It Go, unless they turned on auto-archive in setup (`handover.auto_archive on`, the "Old chats" card), which is that yes in advance: then the NEW session runs `handover.py cleanup --auto --old-session OLD_ID` once it is running and archives the old chat after `handover.auto_archive_idle_min` (default 10) idle minutes. Otherwise check each with `get_session` (not this session, idle for `handover.cleanup_hours`, default 6), `archive_session`, then `handover.py cleanup --mark-session OLD_ID`. This skill cannot delete a chat; archived chats can be unarchived. `tbr.py begin` mentions waiting cleanups at load; `handover.cleanup off` stops that. **Claude chat, Cowork and the apps (no session tools):** a chat cannot call `archive_session`, `get_session` or `create_session`, so there is no session id to archive and `cleanup` used to find nothing. Use the by-hand path: write the handover (`handover.py write --auto`), give the user its name and prompt, and once they say they started the new chat run `handover.py link --manual`. At load `cleanup --brief` then prints one line; `handover.py cleanup --manual` (cards: `cleanup --cards --json`) tells the user how to archive the old chat in the app (its menu > Archive), asks ONE card (Done, Show me how, Not now, Never), and after their yes you run `handover.py cleanup --mark-handover N` (never say it was archived unless they say so; this skill never deletes a chat). **Saving auto-archive never edits settings:** `tbr.py setup --apply --auto-archive on` only saves the choice (`handover.auto_archive on`). Allowing `archive_session` without a prompt edits `.claude/settings.json`, which a permission check may refuse, so it is a separate command (`tbr.py permissions --apply --sessions read --archive`) that you run only after the user approves; if it is refused, auto-archive still works, with one permission prompt. Never put the two in one command. **Safety, in every mode and for both the cards and Archive automatically:** never archive a chat that still has anything running (status working or blocked, a foreground or background task, an agent or subagent, a child session, a tool call that has not returned, or a pending action), and only once it has been idle for `handover.auto_archive_idle_min` minutes (default 10). Run `handover.py cleanup --safe-check FILE` on the facts (get_session, its child sessions from list_sessions, list_events); SKIP means leave it and try again later, SAFE means archive.
6. Stop work in this session after the handover; the new one continues. Handovers hold the user's request and decisions: they stay in the user's own folders and are never committed or uploaded unless the user says so (`.tbr` is gitignored; elsewhere the script warns).

## 7. Handoff

Write `handoff/HANDOFF.md` (template: references/handoff-resume.md; sections Original request, Decisions and constraints, Done, In progress, Remaining steps, Next action, Open questions, Budget, Resume prompt). Next action and Remaining steps name model and effort. Then `tbr.py seal` (exit 0 = sealed; else fix what it lists).

## 8. Resume after a reset or at a set time

Schedule one resume at reset + 5 minutes; never poll or sleep. Claude Code: `tbr.py schedule --tool claude --at auto --model <alias> --effort <level>`, run with the user's OK. Apps: a send-later reminder. Neither: give the user the resume prompt and reset time. On resume, `tbr.py status` and follow it. Detail: references/handoff-resume.md.

## 9. Gates (scripts, not opinions)

| Gate | When | Passes when |
|---|---|---|
| G1 | after the plan | `tbr.py plan` exits 0 |
| G2 | each step | `tbr.py check` exits 0, then `tbr.py log` |
| G3 | handoff | `tbr.py seal` exits 0 |
| G4 | resume | `tbr.py status` exits 0 |
| G5 | end | final checks pass and `tbr.py complete` exits 0 |

Gates make loss detectable and choices repeatable. They cannot confirm a result is right beyond its own check. Never claim 100%.

## 10. One orchestrator session

One session plans, opens and tracks the others. Detail: references/orchestration.md.

- `orchestrate.py spawn-plan --root R`: a brief per remaining step in `handoff/sessions.json`. Names from `orchestrate.py name` (`<project> · step N <title> · <model>/<effort>`).
- `orchestrate.py permissions-carry --root R` carries this session's permissions into every brief.
- `orchestrate.py decide-open --root R --step N`: OPEN_NOW opens the session with its model and effort without asking; ASK asks once, as a card, and offers "always" for this project or All Time (`orchestrate.py set-auto --on --scope ...`). Tell the user Claude can do this for them.
- `orchestrate.py link --root R --step N --session-id ID`: links session, branch, handoff and step.
- `orchestrate.py wait-plan --root R`: one timer per batch at the estimated finish time. Set a scheduled message; never poll.
- On check-back, read the other sessions' status and files to track the project, then `tbr.py status`.
- Every session draws on the same plan limit: gate on plan-wide usage.
- **Depth: fan out, do not chain.** A handover opens a session from a session, so a chain of them reaches depth 8 and every later `create_session`, scheduled task and reminder is refused. One orchestrator session that opens every child itself keeps each child one level below it. `handover.py depth` shows the depth and mode (chain, fanout, manual); within two levels of the limit the handover prompt makes the next session the orchestrator (`orchestrate.py spawn-plan`, then `orchestrate.py session-call` for each step), and at the limit the user starts it. **Future-proof:** the depth is read from whatever `get_session` returns (`handover.py depth --from-json -` finds any field with "depth" in its name, else follows `parent_session_id` through list_sessions rows), and if `create_session` is ever refused for depth, limit or nesting reasons, run `handover.py depth --refused` once: the skill learns that depth as the limit (saved, All Time) and falls back to fan-out and user-started sessions, so a job always finishes. `selftest_depth_sim.py` proves this against a simulated platform with limits 1, 3, 5, 8 and 20. A copy of this skill that lacks `handover.py cleanup` or `handover.py depth` is an older one: tell the user to upload the latest download. **Track and verify (do not assume a session opened):** after every `create_session`, run `get_session` on the new id and pipe it to `handover.py verify-open --session-id ID --from-json -` (`--missing` when get_session finds nothing after a short wait). It prints OPEN (running, idle or completed, no error) or NOT_OPEN (pending, failed or missing), records `opened_status` in the handovers log, and on NOT_OPEN prints the ladder: (a) retry `create_session` once; (b) after two failures, fan out from an orchestrator; (c) at the depth limit, or if that fails too, write the handover and tell the user plainly to start the session (depth 0). Do not stop work in the old session until it prints OPEN. `handover.py track [--from-json -]` (list_sessions rows) lists every handover and child session with its recorded and current status and flags NOT_OPEN, STALE (no activity for 30 minutes) and any with agents or tasks still running; `tbr.py begin` prints one line when a tracked session is NOT_OPEN. `get_session` also returns `lineage: {depth, limit}`: `handover.py depth --from-json -` records the real platform limit (MEASURED), so 8 is only the default. **Orchestrator:** best a session the USER started (depth 0); `orchestrate.py spawn-plan` records each child in `handoff/sessions.json` with `parent_session_id` = the orchestrator; children open no session, task or reminder, and use subagents for heavy reading. **Untested idea:** a scheduled task that starts a fresh session each time (`create_trigger`, `create_new_session_on_fire`) may start at depth 0; it is refused from a deep session, so try it only from a NEW session, then `handover.py depth --trigger-result works|refused`; until then it is only mentioned as an idea in the depth-limit message.
- **Fresh sessions in Make It Go, everywhere.** Every child brief carries the fresh-session rule (`orchestrate.py spawn-plan` adds it), and each instance runs `handover.py alert` after steps (`tbr.py gate` and `log` print it too). Put the same sentence in every sub-agent brief: when `handover.py alert` says SUGGEST or URGENT, write the handover (`handover.py write --auto`) and return its path and name first, because a sub-agent cannot open sessions; its parent or this orchestrator opens the session with `handover.py auto` and `create_session`. `orchestrate.py checkin --run` checks the orchestrator itself and lists any handover written but never opened. Make It Go init allows `handover.py` and `orchestrate.py` and installs the prompt hook, so none of this stops for a permission prompt (a child on a fresh clone gets the hook only if `.claude/settings.json` is committed; the script alerts in `gate` and `log` work regardless).

**Session tools: use them, do not ask the user to do it by hand.** Where the tools exist (the `mcp__claude-code-remote__*` ones in Claude Code), use `list_sessions` and `get_session` to track children, `list_events` (kinds assistant and result) to read their progress, `create_session` to open one, `send_message` to steer it, `set_session_title` and `set_session_tags` to name and tag it, and `send_later` for the wait timer. `orchestrate.py session-call --root R --step N` prints the exact `create_session` arguments. After opening, `get_session` and compare `configured_model` with `session_context.model` and `external_metadata.last_served_model`: a difference means a fallback, so say so. In Make It Go, `tbr.py init` already allowed these tools (never interrupt or archive); in Interactive run `tbr.py permissions --apply --sessions read|all` if the user agrees. Where the tools are absent, give the user the name and the prompt to open themselves. Subagents (the Agent tool) get `model` and `effort` on every call, then confirm with `get_session` or `token_counter.py --by model`.

## 11. After the task

Each is optional. Ask once, as a card, then keep the answer with prefs (this project or All Time). Make It Go asks nothing. Detail: references/after-task.md.

- **Report**: `tbr.py report` (estimates against actual per step; ask for a verdict in Interactive as a card: `tbr.py cards verdict`). Summary with a before/after comparison: `report.py summary --root R` (`report.summary`, on by default).
- **Model comparison** (`compare.after_task`): `report.py whatif` shows tokens, usage %, credits and time on other models and efforts. Energy is an optional advanced column, off by default: it appears with `--advanced` or `prefs.py set display.energy on`, and is always labelled a rough estimate (a per-family guess in `models.json`, not a measurement). The user types the choice, or picks a family, then a revision from `models.json`, then an effort, with Back at each level.
- **Chart** (`visuals.mode`): ask "Show it as a chart?" as a card (always / never / just this time). Draw the default for that function (`charts.py render ... --text`), show the preview, and only then ask whether to save. `charts.py preview` shows up to 3 side by side (`--all` expands). Custom: `charts.py custom`. "Make it my default": `charts.py save-default --function F --chart C --scope ...`. Make It Go with `always`: show the saved default automatically.

## 12. Check-ins, calibration, audit and tips

- **Auto check-in and calibration** (PREVIEW, in testing; `calibrate.auto`, default All Time): `orchestrate.py checkin --run --root R` reports steps done, spend against the estimate, and a calibration that proposes a model or effort change only on a significant difference. Ask about it on the setup card; say it is a preview.
- **Scheduled check-ins**: `orchestrate.py checkin --interval <N>m|h|d|w|mo|off (for example 45m, 6h, 3d, 1mo) --scope project|alltime`, then one scheduled message per interval that runs `checkin --run` and reports.
- **Usage audit** across projects: `report.py audit --since 7d` (by project; flags plan % that disagrees with tokens, duplicate rows, odd sessions, a model that differs from the one asked for).
- **Close error gaps toward 0%**: `report.py gaps --root R --evals DIR` lists each measured error (task failures with a 95% range, estimate-vs-actual error, plan-% rounding, sample sizes too small to separate settings) and the strongest way to close each one: script checks, a golden set run on every change, a second model as reviewer, human verification of samples, repeat runs. `--scaffold DIR` writes a starter golden-set kit (cases, checker, human-review sheet, optional CI). Show it after a task when any error is measured (`x.gaps.after_task on`, this project or All Time). No test proves 0%; quote the upper end of the range.
- **Tips**: `report.py tips` (on by default; `prefs.py set tips off` turns them off). Show them especially when calibration or a check-in finds a difference.

## 13. Evaluating models and efforts

`evaluate.py run --suite tier1|tier2 --models all|current|id,id --efforts all|low,high`, or a custom task: `--suite custom --task "<text>"` with `--check`, `--expect` or `--judge`. Future model ids pass straight through. Cost first with `evaluate.py estimate`; results with `evaluate.py summarize <dir>`. Keep parallelism moderate: other sessions share the plan. To leave an effort out of every `--efforts all` run (for example Max, which cost 5-10x more with no gain so far): `prefs.py set x.eval.exclude_efforts max --scope project|alltime`; naming it explicitly (`--efforts max`) still runs it. `tests.auto` on lets you run useful tests without asking. Detail: references/routing.md.

## 14. Platforms

Same commands in Claude Code (CLI, desktop, web, IDE) and the Claude apps (desktop, web, mobile) wherever Python runs. Without a shell: no log reading, so ask for a /usage or Settings > Usage reading as a card (`tbr.py cards reading`) and label every figure ESTIMATED; defaults go in project instructions or memory; charts become plain-text tables. Files (handoff, ledger, charts) need a project, repo or connected folder. Detail and setup: references/platforms.md.

## Less verbose mode

`display.verbosity less` (or "less verbose"): pass `--less` where a script takes it. Drop explanations, advanced columns, the takeaway sentence and all but one tip; the summary is 5 lines. Never drop MEASURED/ESTIMATED labels, a STOP, a question only the user can answer, or the handoff.

## Token discipline

- Batch independent tool calls into one turn; every turn re-reads everything.
- Avoid idle gaps: a cache re-write after a long pause cost about 10 normal requests once. After a long pause, resume in a fresh session from the handoff.
- Gate on `high`, not `expected`. Size files before reading; never re-read. Send heavy reading to subagents (the Agent tool): they are not sessions and add no depth, only `create_session` does; the lead stays small, agents read and propose, each returns a file path plus at most 5 lines. No narration between steps: the ledger is the progress report.
