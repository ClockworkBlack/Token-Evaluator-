---
name: token-budget-runner
description: "Run any task inside a token or plan-usage budget in Claude Code (or Claude): measure usage, estimate cost, pick model and effort for itself and every subagent, stop before the limit with a checked handoff, resume after a reset, and report estimates against actual usage. Interactive mode plans and waits for a go-ahead; Make It Go mode runs by saved standards. Includes a baseline evaluator for what a plan's 5-hour and weekly limits are worth and whether task costs change month to month. Use whenever a budget, usage limit, token count, plan percentage, handoff, resume, model/effort choice, 'make it go', or token evaluation comes up."
---

# Token Budget Runner

Scripts do the measuring, arithmetic and checking; you answer one routing question per step. All state lives in files, and every `tbr.py` command checkpoints them, so a stop at any moment, planned or not, loses at most the step in progress.

`$S` below is the `scripts` folder in this skill's base directory. It is shorthand for this document only: in a command, write the path out in full (`python3 /full/path/scripts/tbr.py ...`). An unattended run refuses any command that sets a shell variable such as `S=...`. The scripts need Python 3.8+ and nothing else.

| Script | Does |
|---|---|
| `tbr.py` | task folder, evidence, ledger, measured budget gate, estimate, checkpoints, handoff seal, resume brief and schedule |
| `token_counter.py` | measured tokens from Claude Code's logs by span (1m to 1w) and by project, model, effort or session; plan limits; this session's context size |
| `statusline_logger.py` | Claude Code status line that records plan usage %, reset times and effort |
| `evaluator.py` | baseline evaluator: what a plan point is worth, fixed benchmark tasks, month-to-month and plan-to-plan comparisons, history, export (see EVALUATOR.md) |
| `selftest.py` | offline checks of all the scripts; run once after installing |

## Modes

At the start of every use, run `tbr.py mode`:

- `DEFAULT go` or `DEFAULT interactive`: the user chose a default; use it unless their words name the other mode.
- `ASK the user, showing this once:` the first time: show the user the explanation it prints (what each mode does), ask which they want, and whether to keep it as the default. Later it prints a one-line `ASK:` form; ask with that.
- The user's words always win: "make it go" means Make It Go; "plan it first" means Interactive.
- When the user says to always use one ("always make it go", "default to interactive"), run `tbr.py mode go` or `tbr.py mode interactive` (add `--project` for this project only). They can change it at any time the same way; `tbr.py mode --clear` goes back to asking.
- In the Claude apps saved files do not last from one conversation to the next, so suggest the user also writes the default in their project instructions or memory ("Token budget mode: Make It Go"). If that line is present, use it and do not ask.

- **Interactive** ("let's plan", "estimate first", describing a project and asking what it would take): `tbr.py init "<name>" --mode interactive --probe`, then estimate and route (sections 3 and 4), write the plan (section 5), and show the user the plan table, the total against their budget and the plan reading. Stop and wait for their go-ahead; record any change they ask for with `tbr.py decision`. Then run the steps (section 6). At the end the report (section 11) is mandatory.
- **Make It Go** ("make it go", "just do it", "run it"): `tbr.py init "<name>" --mode go --probe`, then run without asking questions, by `tbr.py standards`: its budget when the request names none, its reserve, no tier above `max_tier`, and the gate stops a step when a plan window is at or above `stop_at_plan_pct`. When `apply_permissions` is auto (ask: ask once, at the start), run `tbr.py permissions --apply --project <project folder>` and, if the `fewer-permission-prompts` skill is listed, invoke it too, so the run is not held up by prompts. A question only the user can answer goes under Open questions with the assumption you made, not into a pause. At the end, `tbr.py complete` says whether to ask about the report, show it, or skip it (`report_after_go`).

Change the standards with `tbr.py standards --set key=value` (user-wide) or `--set key=value --project` (this project, in `.claude/tbr-standards.json`). Keys: `mode_default` (go, interactive, or empty to ask; `tbr.py mode` sets it), `budget`, `reserve`, `max_tier`, `report_after_go` (ask, always, never), `schedule_resume`, `apply_permissions` (ask, auto, never), `stop_at_plan_pct`, `log_to` (a folder or git repository the report exports to).

## 0. Size the job first

The procedure costs requests, and each request re-reads the whole context. Measured on one task (three CSV files cleaned, merged and summarised; Sonnet at medium effort; every run graded correct):

| How it was run | Requests | Tokens |
|---|---|---|
| plainly, no skill | 3 | 81k |
| light mode | 4 to 5 | 128k to 168k |
| full mode, no stop | 13 | 474k |
| full mode, two budget stops, two scheduled resumes | 32 | 1,357k |

So:

- **Light mode** (default for small work): the whole task's high estimate is under 25% of the budget left, nothing in it is tier C or D, and no limit reset is near. Run `tbr.py init`, route model and effort (section 4), do the work, run one `tbr.py check`, then `token_counter.py session --spent` and report the line it prints, adding the one further request it names (the reply that reports the figure is not in it yet). No plan, ledger or handoff. On Haiku at low effort the same job took 8 to 13 requests in light mode against 4 plainly (306k to 548k tokens against 116k, about one cent more).
- **Full mode**: anything larger, anything with a tier C or D step, or any task that may cross a reset. Follow every section.

## 1. Measure, don't guess

Label every figure `MEASURED (source)` or `ESTIMATED`.

| Where | Spend | Plan usage and reset time |
|---|---|---|
| Claude Code | `token_counter.py session` (this session; `--spent` prints the spend alone); `token_counter.py --span 1h --since 24h` (any span, `--by project`, `model`, `effort` or `session`) | `token_counter.py limits --probe` (a fresh reading for one small Haiku request; works unattended), or `token_counter.py limits` for the last reading the status line logged |
| Claude apps, and inside any subagent | the `explain-usage` skill, if listed: its JSON totals are measured (skip its chart) | ask the user to read Settings > Usage |
| API / Agent SDK | the `usage` block of each response | Console |

- A subagent's token figure in its completion notice is its final context size, not its spend. Its spend is roughly requests x context. For a measured figure, have the subagent invoke `explain-usage` as its last step and return the JSON line.
- Raw tokens overstate cached re-reads. Against one fresh input token of the same model, a cache read counts 0.1 on Haiku 5.5, 0.05 on Sonnet 5.5 and Opus 5.5, and 0.025 on Fable 5.2; a cache write 1.25 (kept 5 minutes) or 2 (kept 1 hour); an output token 5. `token_counter.py --effective` and `tbr.py estimate` give this weighted figure per model. Thinking is output, so effort is a major cost lever.
- Weighted tokens of different models do not add up: one Opus token costs 40 Haiku tokens. To compare or total across models use `token_counter.py --cost` (list-price dollars; identical to Claude Code's own cost figure on every one of over 300 session totals it was checked against).
- Budgets come in the user's unit: tokens, plan % or dollars; `tbr.py budget` takes any of them and the gate then uses it. Plans differ in their windows (the account this was tested on reports a weekly window only), and readings move in whole percents, so the reading itself cannot gate a small plan-% budget; `tbr.py budget` and the gate convert it to dollars at the lowest measured value of a point (section 3).
- Claude Code does not log every request as a row. The request that compacts a conversation, and small side requests of an interactive session, appear only in its own running totals, which it writes to the log when a run ends. The counter adds them from there; for a session still running, `token_counter.py session` prints them as NOT included.

## 2. Start (one call)

```
python3 $S/tbr.py init "<task name>" <<'EOF'
<the user's request, verbatim>
EOF
```

Then the budget. If the request names none, run `tbr.py budget`, show the user the explanation it prints (what a budget is, its three units, this account's current plan reading and what one point is worth) and ask for an amount. Any amount in any unit is fine: `tbr.py budget 3%` (points of the weekly limit; `--window five_hour` for the 5-hour one), `tbr.py budget 20 usd`, `tbr.py budget 500k tokens`, or `tbr.py budget estimate` when they say to use the estimate (the normal amount: the plan's high total plus the reserve, so write the plan first; before a plan exists, the median cost of their past tasks). It prints the amount in the other two units, labelled ESTIMATED, and saves it for the task, so `tbr.py gate` needs no `--budget`. `--default` (with `--project` for one project) keeps it for later tasks. If nobody is there, the standards' budget applies.

## 3. Estimate (arithmetic)

Each request re-reads the whole context, so cost follows the number of requests and the context size:

`cost = T x C + G x T(T+1)/2 + T x O`. T is requests (tool calls + 1; parallel calls in one turn are one request), C the context now, G its growth per request, O output per request.

- Claude Code: `python3 $S/tbr.py estimate --turns T --from claude` takes C, G and O from this session's log (MEASURED).
- Claude apps or a subagent: `python3 $S/tbr.py estimate --turns T --usage '<earlier explain-usage JSON>' --usage '<later one>'` derives C, G and O from two snapshots (MEASURED).
- The estimate assumes the next requests resemble the last ones. When a step will read material the earlier ones did not (files, long tool output), add it: `--growth <usual growth + bytes to be read / 3 / T>`; likewise `--output <bytes to be written / 3 / T>` when it will write a lot. In testing, a switch from light commands to reading 20 KB files came out 36% low without this and 7% high with it.
- Otherwise pass `--context C`: this session's measured context if known; for a fresh subagent, the first-request context of an earlier one; with nothing measured, 40000 (ESTIMATED).
- T is the one input that is a judgment. Predict it with Sonnet or a stronger model; a Haiku session doubles its own figure (measured accuracy in section 10). Count the requests you will really make: a step chained into one Bash call is 2, not one per command in the chain.
- Claude Code: `tbr.py gate --budget B --spent auto --turns T --step N` measures the spend and C, G and O from this session's log, estimates the step and gates it, in one command. Add `--growth` or `--output` when the step will read or write more than the last ones, `--unit weighted` for weighted budgets. Elsewhere, calibrate once after step 1 (`--factor measured/estimated`) and re-estimate only when a step exceeds its high figure.
- Plan % budgets: one percent is far more than a step, so the reading will not move during one. Gate in points: `tbr.py gate --unit points --window seven_day --budget 5 --spent auto --turns T --step N` converts the budget at the lowest measured dollars per point for that window (the safe side) and gates on measured dollars. The figures come from `evaluator.py model`, which is rebuilt after every measurement. With none measured yet, `evaluator.py calibration add --window seven_day --usd-per-point <figure>` enters one, or `evaluator.py percent --save` derives them free from readings already taken.
- The estimate learns: once 3 or more finished steps exist, `tbr.py estimate` and `tbr.py gate` multiply by the median of measured ÷ estimated from past steps (bounded 0.5 to 3) and say so. `--no-learned` turns it off; an explicit `--factor` replaces it.
- With no logs (Claude apps): `tbr.py estimate --turns T --context-chars <characters in the conversation and files>` converts characters at the measured characters per token (`token_counter.py textrate`; 2.78 built in).

## 4. Route each step

Take the first rule that fits, from 1 down; if two fit, take the higher tier.

1. **D**: a mistake would be irreversible or costly and nothing later would catch it: deleting or overwriting data without a backup; sending, publishing or deploying outside the team; payments; live systems; legal, medical or financial conclusions someone will act on. Also the final independent check of such output.
2. **C**: later steps build on it and no test can confirm it: plans, architecture, schemas and other design choices; a root cause without a reproducing test; analysis conclusions that nothing later re-derives.
3. **B**: writing or judgment that a test, a review step or the user will check: code covered by tests; fixing a bug a test reproduces; drafts, summaries, translations, documentation; research (finding and choosing sources); the handoff (the scripts hold its data and `seal` checks it).
4. **A**: mechanical work a script or comparison verifies: searching, extracting, converting, renaming, counting; copying or moving files you already have; running tests or checks.

| Tier | Model (Claude Code alias) | Effort |
|---|---|---|
| A | haiku | low |
| B | sonnet | medium |
| C | opus | high |
| D | the strongest available: fable, else opus | xhigh |

- Subagents: pass `model` and `effort` on every Agent call, or set them in the subagent definition's frontmatter. A subagent on another model does not take the session's effort: in a logged session at low effort, Haiku and Opus subagents started without an effort ran at medium. Check once that `CLAUDE_CODE_EFFORT_LEVEL`, a `maxEffortLevel` setting or `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` isn't overriding them; if one is, say so. Confirm what actually ran with `token_counter.py --since 15m --by model` and `--by effort`: both are recorded on every request, subagents included.
- Yourself: a running session can't change its own model or effort. It needs at least the highest tier it does itself; steps handed to subagents don't count. If you are below it, ask the user to switch (`/model`, `/effort`) before starting. Nobody there: do only steps at or below your tier, leave the rest under Remaining steps and note the mismatch.
- A step that fails its check goes up one tier, once.
- Tier B work that an automated test fully checks may start at haiku/low: a wrong result fails the test and goes up a tier. In testing, Haiku at low effort passed 22 of 22 attempts at hidden-test coding and reasoning tasks, the same score as Opus at high effort, and followed a ten-rule data specification exactly in 3 of 3 runs. Work that only a person reviews (drafts, summaries, documentation) stays at sonnet.
- Before computing anything from data or configuration, read the documentation beside it (README, data dictionary, schema, decision records) and use the definitions and rules it gives. Do this at every tier and in light mode, and put that sentence in every subagent brief. What the cheaper settings get wrong is the question, not the mechanics: where the answer depended on a definition the request did not state (a data dictionary beside the data said revenue is paid sales less refunds), Haiku at low effort was right in 2 of 11 runs, Haiku at high effort in 4 of 10, Sonnet at medium in 7 of 11 and Opus at high in 10 of 10. With that one sentence added to the prompt, Haiku at low effort was right in 8 of 8, Haiku at high in 8 of 8 and Sonnet at medium in 8 of 8, for one more request, at about 0.4 cents a run on Haiku against 10 cents on Opus. Where nothing written defines the term, ask the user or record the definition you used under Open questions; that case was not tested.
- A check written from the same reading of the task cannot catch a wrong reading: put the definition used into the step's evidence.
- The tiers are a margin, not a measured need. Seven kinds of task were tested, each a few requests long. On six of them, without that sentence, Haiku at low effort was right in 30 of 34 runs, and Haiku at high effort, Sonnet at medium and Opus at high in 90 of 90 between them; the seventh is the one above. So none of the seven needed Opus. Fable 5.2 was right in 36 of 36 runs of three of the tasks at low, medium, high and xhigh effort, the definition task included without the sentence; its effort level changed neither score nor price on these short tasks, and a run cost about twice an Opus run. Long design work was not tested. Say so if asked; do not claim the stronger model was required where it was not shown.
- Subagents write results to files and return the path plus at most 5 lines. Data moves by file or script, never by retyping, so a cheaper model has nothing to lose.
- Keep full precision in intermediate files. Apply rounding and display formatting the user asks for only in final outputs, rounding once after summing; rounding rows early changes totals. Total money in Python, or in awk with `printf "%.2f"`: awk's plain `print` keeps six significant digits, and two Sonnet runs reported 110,099.50 for 110,099.87 that way.

## 5. Plan (emit once, before any stop decision; save it as handoff/PLAN.md)

```
BUDGET <amount + unit> | RESERVE <10% unless the user said otherwise> | SPEND SOURCE <how measured>
SESSION <model/effort> | NEEDS <highest tier done in-session>
# | step | tier | model/effort | est high | done when
0 | setup | - | - | <2 requests> | request.md saved
1 | ... | A | haiku/low | 140k | row-count check passes
TOTAL <sum of highs> | FITS yes, or no (handoff after step n)
```

Take each `est high` from `tbr.py estimate --turns T --from claude` (elsewhere `--context C`), not from a feel for the step: figures written without it left out the context re-read and were 3 to 6 times below what the gate then measured.

Then run `tbr.py plan` (gate G1); fix anything it lists.

## 6. Each step

Where the work is a script, chain the whole step in one Bash call (`tbr.py gate ... && <work> && tbr.py check ... && tbr.py log ...`): four calls would cost four requests.

1. `tbr.py gate --budget B --spent auto --turns T --step N` in Claude Code; elsewhere `--spent S --next <step's high estimate> --step N`. A GO is written to the ledger as "started". Exit 3 means STOP: go to 7.
2. Do the step, or spawn its subagent.
3. `tbr.py check N -- <done-when command>` (or `--sh "<cmd>"`). Its output is kept as evidence; never retype results. The check must be able to fail on a wrong result: compare with an independent count or a second method, not just "the file exists". Keep check scripts inside the task folder, as Python files where you can.
4. `tbr.py log N done "MEASURED|ESTIMATED <spend>" <files produced>`. This also checkpoints every recorded file.
5. Anything the user says mid-task that changes the work: `tbr.py decision <<'EOF' ... EOF`, verbatim, then follow it.

Spent so far: MEASURED by the gate's `--spent auto`, `token_counter.py session` or explain-usage; otherwise ESTIMATED with the formula and the requests actually made.

## 7. Handoff

Write `handoff/HANDOFF.md`, then run `tbr.py seal` (exit 0 = sealed; otherwise fix what it lists). Seal refuses a handoff that disagrees with the records: every step logged done must be named under Done ("Step 1: ..."), every other plan step under Remaining steps or In progress, a started step must have its state described, recorded decisions must be pointed to, and the spend must be labelled.

```
# HANDOFF <task> <time> | ROOT <absolute task folder>
## Original request            handoff/context/request.md (verbatim)
## Decisions and constraints   handoff/context/decisions.md, plus your own decisions with reasons
## Done                        step, files, evidence (handoff/checks/step-N.txt)
## In progress                 exact state of anything half-done
## Remaining steps             plan rows not done: tier, model/effort, estimate, done-when
## Next action                 one concrete first action
## Open questions              what only the user can answer, or "none"
## Budget                      spent (labelled), plan reading and reset time with source
## Resume prompt               Use the token-budget-runner skill. Resume the task in <ROOT>: run python3 <S>/tbr.py status and continue from what it prints. Budget: <amount>.
```

In the resume prompt, `<S>` is the absolute path of `$S`, so a fresh session can run the scripts straight away.

## 8. Resume after a reset or at a set time

Schedule one resume at reset + 5 minutes. Waiting costs nothing; never poll or sleep.

- Claude Code: `python3 $S/tbr.py schedule --tool claude --at auto --model <alias> --effort <level>` takes the time from the measured reset (or use `--at <time>`; it says so when the window is far from used up and the reset is not what you are waiting for), and prints the resume prompt with ready commands for `at`, cron and Windows Task Scheduler. Use the NEEDS tier of the remaining steps; with subagents, sonnet/medium is usually enough. Run the command only with the user's OK.
- An unattended run cannot ask permission. A command that needs approval is refused at once and the session carries on another way; it does not hang (30 one-command cases and 4 real resumes). With the flags `schedule` prints, python3, ls, grep, wc, head, tail, mkdir, rm and writing files inside the folder ran; setting a shell variable, bash, awk, git, curl, node, pip, chmod and a shell redirect to a file outside the folder were refused. `schedule` adds these rules to the resume prompt, which took a real resume from 4 refused commands to 0 or 1. Anything else the task needs must be allowed in advance. python3 itself is allowed in full, so a Python command can still write outside the folder or start another program: the flags prevent accidents, they are not a sandbox.
- Claude apps: a send-later reminder into the same conversation keeps its files. A scheduled task starts a new session, which only sees files in a repo or a connected folder.
- Neither available: give the user the resume prompt and reset time, and say it won't continue on its own.
- A long task likely to hit the limit: schedule the resume at the start and cancel it at the end.

On resume, run `tbr.py status`. It prints the request and the user's decisions verbatim, each plan step's state from the ledger, the next step, whether every recorded file still matches its checkpoint, and any unrecorded file changed since the last ledger row. Then:

- COMPLETE: stop.
- Exit 1: a recorded file is missing or changed. Redo the step it names before anything else.
- "Handoff: sealed ... and current": read HANDOFF.md and continue from its Next action.
- No current handoff (the session was cut off mid-step, or steps were logged after the seal): the brief is the handoff. Redo the step marked STARTED from its start, and rebuild any file listed as possibly half-written rather than trusting it.

The resume prompt's budget is new and counts only this session's spend, which `--spent auto` measures; with plan % readings, use the change since the resume. When all is done: `tbr.py complete` (it refuses while a plan step is not logged done), then cancel any scheduled resume.

## 9. Gates (scripts, not opinions)

| Gate | When | Passes when |
|---|---|---|
| G1 | after the plan | `tbr.py plan` exits 0 |
| G2 | each step | `tbr.py check` exits 0, then `tbr.py log` |
| G3 | handoff | `tbr.py seal` exits 0 |
| G4 | resume | `tbr.py status` exits 0 |
| G5 | end | final checks pass and `tbr.py complete` exits 0 |

For high-stakes output, one tier-D subagent checks the result against request.md without seeing how it was made. Gates make loss detectable and choices repeatable. They confirm that files are intact and that the handoff agrees with the plan, ledger and decisions; they cannot confirm that a step's result is right beyond its own check, or that free text in the handoff is accurate. Never claim 100%.

## 10. Token discipline

- Batch independent tool calls into one turn; every turn re-reads everything.
- Avoid idle gaps mid-task. When the cached conversation has to be written again (after a pause longer than the cache lifetime, or after the context is compacted), that one request costs many times a normal one: about 10 times in one measured case. After a long pause, resuming in a fresh session from the handoff is cheaper.
- Gate on `high`, not `expected`. Measured accuracy of the formula when T is known: on four independent sessions of steady work, `expected` was within 4% of the real raw tokens and within 11% weighted. On one long, varied conversation, raw tokens were off by 10% on average (at most 32%) and `high` always covered them, but the weighted figure missed by 4 to 7 times in the worst of five forecasts, because large writes and one context re-write dominate weighted cost (the cheaper the model's cache reads, the more). So for dollar, plan % and other weighted budgets: set `--output` (bytes to be written / 3 / T) and `--growth` from what the step will actually do, keep steps small, re-measure after every step, and hold in reserve at least the context re-write figure that `estimate` prints.
- Measured accuracy of T itself, on 8 small tasks (2 to 7 requests each, 38 executions): with Sonnet or Opus predicting, the real count went above 1.5 times the prediction in 1 of 38 executions (at most 1.67 times), and Opus tended to predict high. With Haiku predicting it did so in 14 of 38 (at most 3.5 times). In a full-mode run, a step predicted at 6 requests took 1 once it was chained into one call: that error is on the safe side but stops a task early. Tasks of dozens of requests per step were not tested.
- Size files before reading (`wc`, `grep`, `head`); never re-read what you read or wrote.
- Send heavy reading to subagents: their context starts small and is thrown away.
- No narration between steps; the ledger is the progress report.

## 11. After the task: estimate against actual

`tbr.py report [--verdict accepted|partial|rejected] [--note "..."]` puts every estimate beside what was measured:

- per step: the plan's high estimate, the gate's expected and high figures, the actual spend (the session's spend at `log` minus its spend at `gate`, read from the log), whether it stayed under high, and the step's check result;
- precision: mean and worst estimate error, steps within their high figure;
- the task total, the plan readings at start and end, and the points that implies (from your calibrations);
- accuracy: checks passed, and the user's verdict on the result. Ask the user for it in interactive mode; in Make It Go mode, ask only if they want the report.

It writes handoff/REPORT.md and files a summary in the evaluator's history, so estimate accuracy can be tracked across tasks. Show the user the table it prints. Interactive mode: always. Make It Go: as `tbr.py complete` says.

## 12. Plan limits and the baseline evaluator

`evaluator.py` measures the account rather than one task. Use it when asked what a plan's limits are worth, whether tasks got more expensive, or how plans and models compare; EVALUATOR.md beside this file has the details.

- `evaluator.py account --plan <label> --probe`: label the plan (free, pro, max-5x, max-20x, ultra, team...; nothing local says which plan an account has), take a reading, list the windows, limit status, model context and output capacities, and how far back the logs go.
- `evaluator.py percent`: what one point of each window was worth, from readings already taken. Costs nothing.
- `evaluator.py calibrate --points 1`: runs a fixed workload until each window has moved a full point between two readings, then measures it; about 1 to 2 points of usage. Run it with the other Claude platforms idle.
- `evaluator.py sessions`: each session's share of the usage and of the plan points since `--since` (default 5h), with `--session current` (or an ID) for one session: its spend per hour, and how long until the plan reaches `stop_at_plan_pct` at its recent pace. Works mid-session: it reads the logs as they are now.
- Usage from elsewhere (another computer, the Claude apps, a cloud session whose total you can see): `evaluator.py external add --source <name> --usd <cumulative dollars> [--as-of <time>]`, or `--json -` with a session record pasted in. Take one before and one after, each when the totals have just moved (an unchanged total is refused unless `--idle`); `percent` and `calibrate` then account for it, and a point not covered by the snapshots is marked a lower bound.
- `evaluator.py calibration add --window W --usd-per-point X` (or `calibration import <csv or json>`) enters figures measured elsewhere; `evaluator.py model` shows what the gate and estimate will use. Every measurement updates it automatically: no command to run, no permission needed.
- `evaluator.py bench` monthly (same tasks, same settings), then `evaluator.py compare`: flags a task whose cost changed, and plans side by side with `--by plan`.

## 13. Claude apps (web, desktop, mobile) and other platforms

The scripts run wherever code execution is on. In the apps there are no Claude Code logs, no `claude` command, and nothing saved lasts past the conversation, so:

- Mode: as in Modes; the default belongs in project instructions or memory.
- Spend: the `explain-usage` skill's JSON totals where listed (MEASURED), passed to `--usage`; otherwise characters with `--context-chars` (ESTIMATED).
- Plan reading: ask the user for Settings > Usage, then `evaluator.py reading <percent> --window five_hour --platform claude.ai`.
- Dollars per point: from a Claude Code calibration on the same account, entered with `calibration add`.
- Gate with `--spent <figure>` and `--unit usd` or `points`.
- `evaluator.py platforms` lists what each platform can measure.

## Setup in Claude Code (once)

1. Put this folder at `~/.claude/skills/token-budget-runner/` (all projects) or `.claude/skills/token-budget-runner/` (one project).
2. Plan limits work without setup through `limits --probe`. For free readings on every refresh, in `~/.claude/settings.json` set `"statusLine": {"type": "command", "command": "python3 ~/.claude/skills/token-budget-runner/scripts/statusline_logger.py", "refreshInterval": 60}`. Already have a status line? The top of statusline_logger.py shows how to chain it.
3. Run `python3 ~/.claude/skills/token-budget-runner/scripts/selftest.py`; it must end with "0 failed".
4. Run the same script with `--live`. It sends one small request through Claude Code and compares the usage Claude Code reports with what the counter reads from the log. `LIVE CHECK PASSED` means the counter read that request exactly on this machine; `FAILED` names the columns this Claude Code version under-records, and the counter is then a lower bound for those.

Counter options: `--span 1m|30m|1h|1d|1w` (or any N plus m/h/d/w), `--since 30m|6h|7d|30d|all`, `--until`, `--by project|model|effort|session`, `--project NAME`, `--effective`, `--cost`, `--csv`, `--anchor <reset time>`; subcommands `limits [--probe]` and `session [--spent]`. The weights and prices are one table at the top of the weighting code in `token_counter.py` (`RATES`); a model that is not in it is weighted like Haiku and gets no dollar figure. It also reads OpenAI Codex logs if present; `--tool claude` leaves them out.
