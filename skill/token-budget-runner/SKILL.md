---
name: token-budget-runner
description: "Run any task inside a token or plan-usage budget in Claude Code (or Claude): measure usage, estimate cost, pick model and effort for itself and every subagent, stop before the limit with a verified zero-loss handoff, and resume automatically after a reset. Use whenever a budget, usage limit, token count, handoff, resume, or model/effort choice comes up."
---

# Token Budget Runner

Scripts do the measuring, arithmetic and checking; you answer one routing question per step. All state lives in files, so a stop at any moment loses at most the step in progress.

`$S` below is the `scripts` folder in this skill's base directory. The scripts need Python 3.8+ and nothing else.

| Script | Does |
|---|---|
| `tbr.py` | task folder, evidence, ledger, budget gate, estimate, handoff seal and verify, resume schedule |
| `token_counter.py` | measured tokens from Claude Code's logs by span (1m to 1w) and by project, model or session; plan limits; this session's context size |
| `statusline_logger.py` | Claude Code status line that records plan usage % and reset times |
| `selftest.py` | offline checks of all three scripts; run once after installing |

## 0. Size the job first

The full procedure costs about 6 extra requests per session. In testing, a task that took 3 requests done plainly took 20 with the full procedure across a stop and resume, for the same result. So:

- **Light mode** (default for small work): the whole task's high estimate is under 25% of the budget left, nothing in it is tier C or D, and no limit reset is near. Run `tbr.py init`, route model and effort (section 4), do the work, run one `tbr.py check`, report the spend. No plan, ledger or handoff.
- **Full mode**: anything larger, anything with a tier C or D step, or any task that may cross a reset. Follow every section.

## 1. Measure, don't guess

Label every figure `MEASURED (source)` or `ESTIMATED`.

| Where | Spend | Plan usage and reset time |
|---|---|---|
| Claude Code | `token_counter.py session` (this session); `token_counter.py --span 1h --since 24h` (any span, `--by project`, `model` or `session`) | `token_counter.py limits`, once statusline_logger.py is the status line; otherwise ask the user to read `/usage` |
| Claude apps, and inside any subagent | the `explain-usage` skill, if listed: its JSON totals are measured (skip its chart) | ask the user to read Settings > Usage |
| API / Agent SDK | the `usage` block of each response | Console |

- A subagent's token figure in its completion notice is its final context size, not its spend. Its spend is roughly requests x context. For a measured figure, have the subagent invoke `explain-usage` as its last step and return the JSON line.
- Raw tokens overstate cached re-reads. Against one fresh input token, a cache read counts about 0.1, a cache write 1.25 to 2, an output token 5. `token_counter.py --effective` and `tbr.py estimate` give the weighted figure. Thinking is output, so effort is a major cost lever.
- Budgets come in the user's unit: tokens, plan % (5-hour or weekly) or dollars. Use that unit in the gate.

## 2. Start (one call)

```
python3 $S/tbr.py init "<task name>" <<'EOF'
<the user's request, verbatim>
EOF
```

If the budget or its unit is missing, ask once if someone is there; otherwise proceed and checkpoint every step.

## 3. Estimate (arithmetic)

Each request re-reads the whole context, so cost follows the number of requests and the context size:

`cost = T x C + G x T(T+1)/2 + T x O`. T is requests (tool calls + 1; parallel calls in one turn are one request), C the context now, G its growth per request, O output per request.

- Claude Code: `python3 $S/tbr.py estimate --turns T --from claude` takes C, G and O from this session's log (MEASURED).
- Claude apps or a subagent: `python3 $S/tbr.py estimate --turns T --usage '<earlier explain-usage JSON>' --usage '<later one>'` derives C, G and O from two snapshots (MEASURED).
- The estimate assumes the next requests resemble the last ones. When a step will read material the earlier ones did not (files, long tool output), add it: `--growth <usual growth + bytes to be read / 3 / T>`; likewise `--output <bytes to be written / 3 / T>` when it will write a lot. In testing, a switch from light commands to reading 20 KB files came out 36% low without this and 7% high with it.
- Otherwise pass `--context C`: this session's measured context if known; for a fresh subagent, the first-request context of an earlier one; with nothing measured, 40000 (ESTIMATED).
- Plan % budgets: after step 1, divide the change in % by the change in effective tokens and convert estimates with that ratio.
- Claude Code: run `tbr.py estimate --from claude` in the same Bash call as each gate; it re-measures growth and output from the log, and both shift as the work changes. Elsewhere, calibrate once after step 1 (`--factor measured/estimated`) and re-estimate only when a step exceeds its high figure.

## 4. Route each step

Take the first rule that fits, from 1 down; if two fit, take the higher tier.

1. **D**: a mistake would be irreversible or costly and nothing later would catch it: deleting or overwriting data without a backup; sending, publishing or deploying outside the team; payments; live systems; legal, medical or financial conclusions someone will act on. Also the final independent check of such output.
2. **C**: later steps build on it and no test can confirm it: plans, architecture, schemas and other design choices; a root cause without a reproducing test; analysis conclusions.
3. **B**: writing or judgment that a test, a review step or the user will check: code covered by tests; fixing a bug a test reproduces; drafts, summaries, translations, documentation; research (finding and choosing sources); the handoff (the scripts hold its data and `seal` checks it).
4. **A**: mechanical work a script or comparison verifies: searching, extracting, converting, renaming, counting; copying or moving files you already have; running tests or checks.

| Tier | Model (Claude Code alias) | Effort |
|---|---|---|
| A | haiku | low |
| B | sonnet | medium |
| C | opus | high |
| D | the strongest available: fable, else opus | xhigh |

- Subagents: pass `model` and `effort` on every Agent call, or set them in the subagent definition's frontmatter. Check once that `CLAUDE_CODE_EFFORT_LEVEL`, a `maxEffortLevel` setting or `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` isn't overriding them; if one is, say so. Confirm the model that actually ran with `token_counter.py --since 15m --by model`.
- Yourself: a running session can't change its own model or effort. It needs at least the highest tier it does itself; steps handed to subagents don't count. If you are below it, ask the user to switch (`/model`, `/effort`) before starting. Nobody there: do only steps at or below your tier, leave the rest under Remaining steps and note the mismatch.
- A step that fails its check goes up one tier, once.
- Tier B work that an automated test fully checks may start at haiku/low: a wrong result fails the test and goes up a tier. In testing, Haiku at low effort passed 22 of 22 attempts at hidden-test coding and reasoning tasks, the same score as Opus at high effort. Work that only a person reviews (drafts, summaries, documentation) stays at sonnet.
- Tiers C and D are a margin against errors nothing would catch, not a measured need: on self-contained problems the cheaper models scored the same. Say so if asked; do not claim the stronger model was required.
- Subagents write results to files and return the path plus at most 5 lines. Data moves by file or script, never by retyping, so a cheaper model has nothing to lose.
- Keep full precision in intermediate files. Apply rounding and display formatting the user asks for only in final outputs, rounding once after summing; rounding rows early changes totals.

## 5. Plan (emit once, before any stop decision; save it as handoff/PLAN.md)

```
BUDGET <amount + unit> | RESERVE <10% unless the user said otherwise> | SPEND SOURCE <how measured>
SESSION <model/effort> | NEEDS <highest tier done in-session>
# | step | tier | model/effort | est high | done when
0 | setup | - | - | <2 requests> | request.md saved
1 | ... | A | haiku/low | 140k | row-count check passes
TOTAL <sum of highs> | FITS yes, or no (handoff after step n)
```

Then run `tbr.py plan` (gate G1); fix anything it lists.

## 6. Each step

Where the work is a script, chain the whole step in one Bash call (`tbr.py gate ... && <work> && tbr.py check ... && tbr.py log ...`): four calls would cost four requests.

1. `tbr.py gate --budget B --spent S --next <step's high estimate>`. Exit 3 means STOP: go to 7.
2. Do the step, or spawn its subagent.
3. `tbr.py check N -- <done-when command>` (or `--sh "<cmd>"`). Its output is kept as evidence; never retype results.
4. `tbr.py log N done "MEASURED|ESTIMATED <spend>" <files produced>`.
5. Anything the user says mid-task that changes the work: `tbr.py decision <<'EOF' ... EOF`, verbatim, then follow it.

Spent so far: MEASURED from `token_counter.py session` or explain-usage; otherwise ESTIMATED with the formula and the requests actually made.

## 7. Handoff

Write `handoff/HANDOFF.md`, then run `tbr.py seal` (exit 0 = sealed and verified; otherwise fix what it lists).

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
## Resume prompt               Use the token-budget-runner skill. Resume the task in <ROOT>: run python3 <S>/tbr.py status, then python3 <S>/tbr.py verify, then continue from handoff/HANDOFF.md. Budget: <amount>.
```

In the resume prompt, `<S>` is the absolute path of `$S`, so a fresh session can run the scripts straight away.

## 8. Resume after a reset or at a set time

Schedule one resume at reset + 5 minutes. Waiting costs nothing; never poll or sleep.

- Claude Code: `python3 $S/tbr.py schedule --tool claude --at auto --model <alias> --effort <level>` takes the time from the measured reset (or use `--at <time>`), and prints the resume prompt with ready commands for `at`, cron and Windows Task Scheduler. Use the NEEDS tier of the remaining steps; with subagents, sonnet/medium is usually enough. Run the command only with the user's OK. An unattended run can't ask permission, so the tools it needs must be allowed in advance.
- Claude apps: a send-later reminder into the same conversation keeps its files. A scheduled task starts a new session, which only sees files in a repo or a connected folder.
- Neither available: give the user the resume prompt and reset time, and say it won't continue on its own.
- A long task likely to hit the limit: schedule the resume at the start and cancel it at the end.

On resume: `tbr.py status` (COMPLETE: stop), `tbr.py verify` (exit 1: stop and report), read only HANDOFF.md, continue from Next action. The resume prompt's budget is new and counts only this session's spend: `token_counter.py session` covers this session; with plan % readings, use the change since the resume. When all is done: `tbr.py complete`, then cancel any scheduled resume.

## 9. Gates (scripts, not opinions)

| Gate | When | Passes when |
|---|---|---|
| G1 | after the plan | `tbr.py plan` exits 0 |
| G2 | each step | `tbr.py check` exits 0, then `tbr.py log` |
| G3 | handoff | `tbr.py seal` exits 0 |
| G4 | resume | `tbr.py verify` exits 0 |
| G5 | end | every step logged done, final checks pass, `tbr.py complete` |

For high-stakes output, one tier-D subagent checks the result against request.md without seeing how it was made. Gates make loss detectable and choices repeatable; they cannot make the work infallible, so never claim 100%.

## 10. Token discipline

- Batch independent tool calls into one turn; every turn re-reads everything.
- Avoid idle gaps mid-task. When the cached conversation has to be written again (after a pause longer than the cache lifetime, or after the context is compacted), that one request costs many times a normal one: about 10 times in one measured case. After a long pause, resuming in a fresh session from the handoff is cheaper.
- Gate on `high`, not `expected`. Measured accuracy: on five independent sessions of steady work, `expected` was within 4% of the real raw tokens and within 11% weighted. On one long, varied conversation, raw tokens were off by 10% on average (at most 32%) and `high` always covered them, but the weighted figure missed by up to 4 times, because large writes and one context re-write dominate weighted cost. So for plan % and other weighted budgets: set `--output` (bytes to be written / 3 / T) and `--growth` from what the step will actually do, keep steps small, re-measure after every step, and hold in reserve at least the context re-write figure that `estimate` prints.
- Size files before reading (`wc`, `grep`, `head`); never re-read what you read or wrote.
- Send heavy reading to subagents: their context starts small and is thrown away.
- No narration between steps; the ledger is the progress report.

## Setup in Claude Code (once)

1. Put this folder at `~/.claude/skills/token-budget-runner/` (all projects) or `.claude/skills/token-budget-runner/` (one project).
2. Plan limits: in `~/.claude/settings.json` set `"statusLine": {"type": "command", "command": "python3 ~/.claude/skills/token-budget-runner/scripts/statusline_logger.py", "refreshInterval": 60}`. Already have a status line? The top of statusline_logger.py shows how to chain it.
3. Run `python3 ~/.claude/skills/token-budget-runner/scripts/selftest.py`; it must end with "0 failed".
4. Run the same script with `--live`. It sends one small request through Claude Code and compares the usage Claude Code reports with what the counter reads from the log. `LIVE CHECK PASSED` means the counter is exact on this machine; `FAILED` names the columns this Claude Code version under-records, and the counter is then a lower bound for those.

Counter options: `--span 1m|30m|1h|1d|1w` (or any N plus m/h/d/w), `--since 30m|6h|7d|30d|all`, `--until`, `--by project|model|session`, `--project NAME`, `--effective`, `--csv`, `--anchor <reset time>`; subcommands `limits` and `session`. It also reads OpenAI Codex logs if present; `--tool claude` leaves them out.
