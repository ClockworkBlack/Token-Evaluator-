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

## Shared plan limit

Other sessions, the user's own included, draw on the same plan limit. Gate on plan-wide usage (`token_counter.py limits --probe`, or a /usage reading the user gives), not this session's spend alone. Keep parallel children few, and size each batch as a share of what the plan has left. Fetch before every push: another session may have pushed to the branch.

## Model and effort for the orchestrator

The orchestrator itself runs at sonnet/medium when children do the planning and design; at opus/high when it writes the plan itself. It cannot change its own model: if it needs a higher tier, ask the user to switch (or, with `sessions.auto_switch_model` on, open a fresh session at the needed tier from a sealed handoff).

## Live budget

`orchestrate.py budget-live --root R --amount X` (or `--normal`) changes the budget mid-task and says whether the next step still fits. It calls `tbr.py budget`.
