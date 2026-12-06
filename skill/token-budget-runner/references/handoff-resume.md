# Handoff and resume: the detail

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

`<S>` is the absolute path of the scripts folder, so a fresh session can run the scripts straight away. Seal refuses a handoff that disagrees with the records: every step logged done must be named under Done ("Step 1: ..."), every other plan step under Remaining steps or In progress, a started step must have its state described, recorded decisions must be pointed to, and the spend must be labelled.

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
