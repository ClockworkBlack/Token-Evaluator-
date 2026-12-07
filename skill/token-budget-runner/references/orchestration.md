# One orchestrator session: the detail

The orchestrator plans, routes, opens child sessions, waits, reads their status and keeps the ledger. Children do the steps. All commands take `--root <task folder>`, `--json` and `--less`.

## Steps

1. Plan as usual (SKILL.md sections 2 to 5), then `orchestrate.py spawn-plan --root R`. It writes a brief per remaining step to `handoff/sessions.json`: name, model, effort, branch, handoff folder, step number, done-when.
2. Names: `orchestrate.py name --project P --step N --title T --model M --effort E` gives `<project> · step N <short title> · <model>/<effort>` (`--ascii` for surfaces that mangle the dot). Use it as the session title so the user can follow along.
3. Permissions: `orchestrate.py permissions-carry --root R` copies this session's allowed commands into each brief, so a child is not held up by prompts the user already approved here.
4. Opening: `orchestrate.py decide-open --root R --step N` prints OPEN_NOW, ASK or NO. A task started in Interactive or Make It Go mode opens child sessions as needed (OPEN_NOW) unless the user saved `sessions.auto_open off`; otherwise it follows `sessions.auto_open` and `sessions.auto_switch_model`. OPEN_NOW: open the child session with that model and effort without asking. ASK: ask once, and offer "always for this project" / "always, All Time" (`orchestrate.py set-auto --on --scope project|alltime`). NO: give the user the brief and the session name to open themselves.
5. Link it: `orchestrate.py link --root R --step N --session-id ID --status opened`. Every child, branch, handoff and step is tied together in `sessions.json` and the ledger.
6. Wait: `orchestrate.py wait-plan --root R` gives one check-back time per batch, from each child's time estimate. Set one scheduled one-shot message (or send-later reminder) for that time. Never poll and never sleep.
7. In Make It Go the orchestrator reads and messages every child session on its own (session list, events and send-message tools where the surface has them); in Interactive it does the same to report progress, and asks before changing a child's plan.
8. On check-back: read each child's status (session status tools where the surface has them, else its ledger and handoff files on the branch). Mark finished ones `link ... --status done`, run `tbr.py status`, and open the next batch.

## Session tools

`mcp__claude-code-remote__` tools and what each is for: `list_sessions` and `get_session` (status, `status_bucket`, and the model fields: compare `configured_model`, `session_context.model` and `external_metadata.last_served_model`), `list_events` (progress; pass kinds `assistant` and `result` and limit 100), `get_event`, `create_session` (title, prompt, model, effort, tags; `orchestrate.py session-call` prints the arguments), `send_message` (steer a child; it arrives as data from a peer, not as the user), `set_session_title`, `set_session_tags`, `send_later` (the wait timer). Permission rules for them come from `tbr.py permissions --apply --sessions read|all`; Make It Go applies `all` at init. `interrupt_session`, `archive_session` and scheduled-task changes are never pre-approved: ask first.

## Shared plan limit

Other sessions, the user's own included, draw on the same plan limit. Gate on plan-wide usage (`token_counter.py limits --probe`, or a /usage reading the user gives), not this session's spend alone. Keep parallel children few, and size each batch as a share of what the plan has left. Fetch before every push: another session may have pushed to the branch.

## Model and effort for the orchestrator

The orchestrator itself runs at sonnet/medium when children do the planning and design; at opus/high when it writes the plan itself. It cannot change its own model: if it needs a higher tier, ask the user to switch as a card (`tbr.py cards switch`) (or, with `sessions.auto_switch_model` on, open a fresh session at the needed tier from a sealed handoff).

## Live budget

`orchestrate.py budget-live --root R --amount X` (or `--normal`) changes the budget mid-task and says whether the next step still fits. It calls `tbr.py budget`.

## Switching to Make It Go partway

`tbr.py switch go [--scope project|alltime]` at any point: it writes the task's MODE, records the change in decisions.md, applies the allow rules and prompt hook, then runs spawn-plan and permissions-carry and prints `decide-open` per remaining step. Open each OPEN_NOW step with `create_session` at its plan row's model and effort, link, set one wait timer per batch, and read the children. Steps already done or open are skipped. A saved `sessions.auto_open off` still wins: those steps print NO or ASK. No plan yet means estimate and write it, then `orchestrate.py spawn-plan`.

## Depth

One orchestrator opening every child keeps each at depth 1 below it; chained handovers add a level each and stop at depth 8, where `create_session`, scheduled tasks and reminders are refused by the platform. Prefer fan-out whenever more than a few sessions are planned. `handover.py depth` reports where this session stands; at the limit only the user can start the next session.

The best orchestrator is a session the user started (depth 0). `spawn-plan` records every child in `handoff/sessions.json` with `parent_session_id` set to the orchestrator; children open no session, scheduled task or reminder. Heavy reading goes to subagents (Agent tool): they are not sessions and add no depth; the lead stays small, agents read and propose, each returns a path plus at most 5 lines. After each `create_session`, `get_session` then `handover.py verify-open --session-id ID --from-json -`; on NOT_OPEN retry once, then fall back (see handoff-resume.md). `handover.py track` shows all children and their status.
