# Session and platform findings (2026-12-07 sessions)

These came out of building and using the skill across a chain of handover sessions. The skill's instructions already act on them (pointers at the end of each item); this page records them as findings, with how each was learned, because RESULTS.md does not have them.

## Session depth

- **MEASURED: `get_session` (no id) returns `lineage: {"depth": N, "limit": 8}`**, plus `parent_session_id`, `session_status`, `status_bucket`, `foreground_active` and `external_metadata.context_usage`. So both the session's depth and the platform's limit are reported, not guessed. Read by `handover.py depth --from-json -` (SKILL.md section 10).
- **The platform refuses `create_session`, scheduled tasks and reminders from a session at depth 8.** Each session opened by another adds one level; a session a person starts is depth 0. Archiving old sessions does not lower the depth. A chain of handovers therefore stops by itself after 8 hops. (The `limit: 8` is MEASURED from `lineage`; the refusal itself is what the platform documents and the skill was built around; `handover.py depth --refused` learns a lower limit if one is ever met.)
  > **Corrected 2026-12-11** (Update 1b `corrections.md` item 15; applied and logged in [Update 3](Update%203/README.md)): seen live, not only documented: `create_session` was refused at depth 8 of 8 (Compiler resumes 9 and 10).
- **Subagents add no depth.** Agents launched with the Agent tool are not sessions; only `create_session` makes one. Heavy reading belongs in subagents, the lead session stays small.
- **Fan-out beats chaining.** One orchestrator opening every child keeps each child at orchestrator depth + 1; the best orchestrator is one the user started (depth 0). `selftest_depth_sim.py` runs the policy against simulated limits 1, 3, 5, 8 and 20 and a platform where new sessions sometimes stay pending or fail; every job finishes with at most one refused call.
- **Observed chain length:** handover names reached "resume 21" for this repository's work by 2026-12-07 (from the user's message), more than one chain of 8, which implies some sessions in the line were started by hand (depth 0); the depths of the individual sessions were not recorded.
  > **Corrected 2026-12-11** (Update 1b `corrections.md` item 14; applied and logged in [Update 3](Update%203/README.md)): the handover chain reached resume 27 (Compiler handover log, 8 Dec).

## Opening and tracking sessions

- **A created session is not necessarily open.** `create_session` can return a session that stays `pending` or ends `failed`. The skill now checks: `get_session` on the new id, then `handover.py verify-open`; OPEN = running, idle or completed with no error. Ladder: retry once; after two failures fan out; at the limit, the user starts it. Not yet seen live: no real create_session failed during these sessions, so the ladder is tested only in simulation.
- **Context size of a long session, MEASURED:** the session that wrote one handover was at 39.7% of a 1,000,000-token window (396,707 tokens per request); the fresh session was estimated to save about 63% of the weighted tokens of continuing (ESTIMATED).

## Claude chat, Cowork and the apps

- **No session log.** The fresh-session check read Claude Code's own `~/.claude/projects/**/*.jsonl`; chat and Cowork write none, so the check always said NO. Fix: `handover.py context --pct | --tokens | --chars` (ESTIMATED, 3.5 characters a token plus a 22,000-token system prompt). Tested on the command line only.
- **No session tools.** A chat cannot call `create_session`, `get_session` or `archive_session` and does not know its own session id, so cleanup always found nothing. Fix: `handover.py link --manual`, `cleanup --manual`, `--mark-handover N`; the user archives the old chat in the app. Tested on the command line only.

## Permissions

- **Reported (by a later session, quoted by the user): in auto mode, a permission check refused a command that both saved a setting and wrote allow rules into `.claude/settings.json`**, and the saved setting was lost with it (`tbr.py setup --apply --auto-archive on`). Rule learned: never bundle a settings edit that grants permissions with anything else; it is a separate command the user approves. The skill now keeps them apart.
- The same edit is also the only way to stop the archive prompt, so without it auto-archive still works, with one prompt.

## Build hygiene

- **A stale plugin copy fails `selftest_setup.py`** ("the plugin's scripts match skill/"). It looked like a flaky test once; it was a skipped `tools/build_dist.py`. Run the build after every change, before the self-tests.
