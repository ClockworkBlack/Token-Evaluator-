# Handoff and resume: the detail

## Fresh session to save tokens (`handover.py`)

`handover.py check` measures this session's context (`token_counter.py session`), estimates the requests still ahead (6 per remaining plan step, else 15), and compares the weighted cost of continuing here against writing a handover and starting fresh (a new session reads about 25k tokens of its own context and starts with a cold cache). Weights: cache write 2x, cache read 0.1x, output 5x. A pause of 5 minutes or more counts the cache here as cold. It says SUGGEST only when the saving is at least 50k weighted tokens and 15% of the cost of continuing. Every figure is labelled MEASURED (context) or ESTIMATED (requests ahead, saving).

Formats: document (markdown), memory (a note with frontmatter in Claude's memory folder for this project plus a line in its MEMORY.md), artifact (one self-contained HTML page; publish it privately with the artifact tools only if the user wants a link). Locations: `task` (handoff/handovers/), `project` (.tbr/handovers/, never committed), `alltime` (<All Time folder>/handovers/), `memory`, or any folder. Saved as `handover.format` and `handover.location`; `handover.action` (ask, open, write, off) decides whether to open without asking; `handover.suggest off` silences the suggestion. `handover.py where` prints each folder; `handover.py link --session-id ID` records the opened session in handoff/handovers/handovers.json (a folder with its own .gitignore of `*`, so handovers are never committed; an older handoff/handovers.json is still read).

## HANDOFF.md template

Write each section's text on the lines under its heading (a heading with nothing under it is refused), then run `tbr.py seal`.

```
# HANDOFF <task> <time> | ROOT <absolute task folder>
## Original request
handoff/context/request.md (verbatim)
## Decisions and constraints
handoff/context/decisions.md, plus your own decisions with reasons
## Done
step, files, evidence (handoff/checks/step-N.txt)
## In progress
exact state of anything half-done
## Remaining steps
plan rows not done: tier, model/effort, estimate, done-when
## Next action
one concrete first action, with the model and effort to run it on
## Open questions
what only the user can answer, or "none"
## Budget
spent (labelled), plan reading and reset time with source
## Resume prompt
Use the token-budget-runner skill. Resume the task in <ROOT>: run python3 <S>/tbr.py status and continue from what it prints. Budget: <amount>. Model/effort: <alias>/<level>.
```

`<S>` is the path of the scripts folder, so a fresh session can run the scripts straight away: the absolute path, or in a public repository a form with no home, account or organisation ID in it: project-relative (`skill/token-budget-runner/scripts`) or `${CLAUDE_SKILL_DIR}/scripts`. `<ROOT>` may likewise be relative to the project (git) root. `tbr.py seal` accepts all of these, so a handoff in a public repo never has to hold an ID. Seal refuses a handoff that disagrees with the records: every step logged done must be named under Done ("Step 1: ..."), every other plan step under Remaining steps or In progress, a started step must have its state described, recorded decisions must be pointed to, and the spend must be labelled.

## Scheduling a resume

- Claude Code: `tbr.py schedule --tool claude --at auto --model <alias> --effort <level>` takes the time from the measured reset (or `--at <time>`), and prints the resume prompt with ready commands for `at`, cron and Windows Task Scheduler. Use the NEEDS tier of the remaining steps; with subagents, sonnet/medium is usually enough. Run it only with the user's OK, unless `schedule_resume` in `tbr.py standards` says otherwise.
- Cloud sessions with scheduling tools: a one-shot message back into this session at reset + 5 minutes.
- Claude apps: a send-later reminder into the same conversation keeps its files. A scheduled task starts a new session, which only sees files in a repo or connected folder.
- Neither available: give the user the resume prompt and reset time, and say it won't continue on its own.
- A long task likely to hit the limit: schedule the resume at the start and cancel it at the end.

## Unattended runs

An unattended run cannot ask permission. A command that needs approval is refused at once and the session carries on another way; it does not hang (30 one-command cases and 4 real resumes). With the flags `schedule` prints, python3, ls, grep, wc, head, tail, mkdir, rm and writing files inside the folder ran; setting a shell variable, bash, awk, git, curl, node, pip, chmod and a shell redirect outside the folder were refused. `schedule` adds these rules to the resume prompt, which took a real resume from 4 refused commands to 0 or 1. Anything else the task needs must be allowed in advance (`tbr.py permissions --apply`, `orchestrate.py permissions-carry`). The flags prevent accidents; they are not a sandbox.

## On resume

Run `tbr.py status`. It prints the request and decisions verbatim, each step's state, the next step, whether every recorded file still matches its checkpoint, and any unrecorded file changed since the last ledger row.

- COMPLETE: stop.
- Exit 1: a recorded file is missing or changed. Redo the step it names first.
- "Handoff: sealed ... and current": read HANDOFF.md and continue from its Next action.
- No current handoff: the brief is the handoff. Redo the step marked STARTED from its start, and rebuild any file listed as possibly half-written.

The resume prompt's budget counts only this session's spend, which `--spent auto` measures; with plan % readings, use the change since the resume. Other sessions on the same plan also move the reading: gate on the plan-wide reading, not this session's spend alone. When all is done: `tbr.py complete`, then cancel any scheduled resume.


## Alerts: when a fresh session is flagged

`handover.py alert` is the quiet version of `check`: it prints nothing unless there is something to say, and one line when there is.

| Level | When | What to do |
|---|---|---|
| WATCH | context per request is 100k tokens or more, but a switch would not pay yet | nothing; it says so |
| SUGGEST | a fresh session saves at least 50k weighted tokens and 25% of the cost of continuing | ask the cards at the next step boundary |
| URGENT | context is 200k or more, or the saving is 40% or more | do not start another long step here |

A level is said once per session. It is said again only when the level rises or the window has filled 5% more since the last alert (state in `handover-alerts.json` in the All Time folder). `handover.py snooze` records "continue here" for the same 30k. `handover.suggest off` silences everything. Where it shows up: after every `tbr.py gate` and `tbr.py log`, and, with the hook (`handover.py hook --apply`, project settings, or `--user`), before every prompt. Make It Go init installs the hook. All context figures are MEASURED; requests ahead and the saving are ESTIMATED.

The SUGGEST threshold is yours to set: `handover.py threshold --percent 5 --tokens 20000 --scope project|alltime` (saved as `handover.min_percent` and `handover.min_tokens`; defaults 15% and 50,000). Lower percentages suggest a fresh session sooner, at the price of more switches; the tokens floor keeps tiny savings from triggering. `handover.py threshold` alone shows the current values, and every `check` and alert names the threshold it used.

## The check at every activation

`handover.py start` runs when the skill loads, including on the first prompt of a session, and again at every later activation. It prints one line, then (Interactive) the cards, all in one AskUserQuestion call:

- **What to do** about a fresh session. When it would save tokens: write the handover and open a fresh session, write only, continue here, or stop suggesting; a saved answer is listed first as "your saved default" but is still asked. When it would not pay: continue here (first), start a fresh session anyway, change the threshold, or stop asking at every start (`handover.always_card off`).
- **The saving threshold**, only when a fresh session is worth a look: the current value and where it was set, 10%, 5%, or Other for any percent.
- **How long it lasts**: just this session, this project with all related sessions, or All Time. `handover.py threshold --scope session|project|alltime` stores it: session in `handover-alerts.json` (gone with the session), project and All Time as `handover.min_percent` and `handover.min_tokens`. Precedence: this session, this project, All Time, then the built-in 25% and 50,000 tokens.

### Make It Go: sessions open by themselves, in every instance

Make It Go asks none of these. When the check says SUGGEST, `handover.py auto` writes the handover with the saved answers (else a document in the task folder) and prints the `create_session` call (name, model, effort, prompt, branch). The session that sees it opens it, tells the user the name, and stops. This applies to the orchestrator, every child session (each child brief carries the fresh-session rule), and any session that runs sub-agents. A sub-agent cannot open sessions: it writes the handover (`handover.py write --auto`) and returns the path and name first, and its parent or the orchestrator opens the session. `orchestrate.py checkin --run` checks the orchestrator itself and lists any handover written but never opened. Make It Go init allows `handover.py` and `orchestrate.py` without a permission prompt and installs the prompt hook. Respect for explicit choices stays: `handover.suggest off` or `handover.action off` turns it all off.

## Preflight at every load

`handover.py preflight [--probe] [--json]` runs before the setup cards. Inputs: the last plan reading (weekly and 5-hour used %, at most 6 hours old) and the measured context. Output: OK, PLAN_TIGHT (>= `handover.plan_warn_pct`, default 75), FRESH_NOW (context saving over the threshold), WAIT_FOR_RESET (>= `stop_at_plan_pct`, default 90; a fresh session does not help because every session shares the plan limit) or NO_READING. Make It Go acts without asking; Interactive asks one card. `prefs.py set handover.preflight off` disables it.

## Archiving old chats

After a handover opens a new session, link both ends: `handover.py link --session-id NEW --from-session-id OLD`. `handover.py cleanup` then lists every old chat that has a finished handover and a new session, `cleanup --cards --json` gives the cards (archive all, pick which, not now, never ask; keep or delete the handover files), and `cleanup --mark-session OLD [--delete-file]` records an archive. The archive itself is the `archive_session` tool, called per chat after `get_session` shows it is not the current session and has been idle for `handover.cleanup_hours` (default 6). An archive needs the user's yes in every mode, Make It Go included, unless they turned on auto-archive in setup (the "Old chats" card, `handover.auto_archive on`): that is the yes in advance. Then `write`/`auto --from-session-id OLD` puts the old id in the new session's prompt, and the new session, once running, runs `handover.py cleanup --auto --old-session OLD`, which archives the old chat after `handover.auto_archive_idle_min` (default 10) idle minutes. Handover files are never deleted automatically. Archived chats can be unarchived; the skill has no tool to delete a chat, so delete from the app. `handover.cleanup off` turns the load-time mention off.

## Session depth

The platform refuses `create_session`, scheduled tasks and reminders from a session at depth 8 (each session opened by another adds one; a session the user starts has depth 0). It is a platform rule, not a setting, and archiving old sessions does not lower it. `handover.py depth` shows it (MEASURED when recorded from `get_session` with `handover.py depth --set N`, ESTIMATED from the handovers opened here, else unknown). Modes: **chain** (room to spare: hand over as usual); **fanout** (within two levels of the limit: the handover prompt makes the next session an orchestrator that opens every later session itself, children one level below it and opening nothing); **manual** (at the limit: preflight says DEPTH_LIMIT, there is no "open" option, `handover.py auto` prints no `create_session` call, and the user is told plainly, before any work, to start the session themselves). The limit assumed is `handover.depth_limit` (default 8).

Future-proofing: `handover.py depth --from-json FILE|-` reads the depth from any get_session shape (a field with "depth" in its name, else the `parent_session_id` chain). `handover.py depth --refused` records that the platform refused a new session at this depth and makes it the limit, so a lowered or unknown platform limit costs at most one refusal. Whatever happens, the handover is a file and a session the user starts has depth 0, so work can always resume.

### Did it open? (`verify-open`, `track`)

After `create_session`: `get_session` on the new id, then `handover.py verify-open --session-id ID --from-json -` (or `--missing`). OPEN = running, idle or completed with no error; NOT_OPEN = pending, failed or missing. The result is saved in the handovers log (`opened_status`, `opened_checked_at`, `open_failures`; a retry linked with `handover.py link` moves the failed id to `failed_ids`). Ladder: retry `create_session` once; after two failures fan out from an orchestrator; at the limit or if that also fails, write the handover and tell the user plainly to start it (depth 0). Never stop work in the old session before OPEN. `handover.py track [--from-json -]` lists all tracked sessions (handovers and orchestrator children) with recorded and current status; `--brief` is the one line `tbr.py begin` prints. `handover.py depth --from-json -` also reads `lineage.limit` from get_session and saves it as the MEASURED limit. Opt-in experiment: `handover.trigger_fresh` (unknown, works, refused), set by `handover.py depth --trigger-result works|refused`, only changes the wording of the depth-limit message.
