
--- 2026-12-10T15:51:25+00:00 ---
Setup cards (user, 2026-12-10): Make It Go; budget "just use normal amount"; numbers as usage % of plan; auto check-in and calibration OFF; detail normal; old chats: archive automatically; reminder hook: yes, this project; plan reading: "No, not now" (so no --probe: figures stay in dollars and tokens, plan % unknown); keep these answers for this project.
Make It Go choices (recommended option taken, no card):
- Standing user decisions from work/harder-evals (2026-12-07) are treated as still in force: NO Max effort on any model; NO Fable 5.2 in pilots or tuning (never at high) until the user asks. Top probe is therefore Opus 5.5 high. Open question for the user: lift the Fable hold for a ceiling probe?
- Scope: two new suites. tier4 = no-tools ladders (8 families x 8 levels, one call per task, seeded instances, unbounded levels). tier4tools = with-tools certificate ladders (planted solutions, checkable by the model itself, so the self-check loop is the task, not a shortcut). Reason: RESULTS section 13 measured that README rules and self-checkable tool tasks do not separate models, and exact work at scale without tools does.
- Builders run as subagents (Agent tool) in this container with model and effort named per plan row, not as child sessions: they share files, add no session depth, and each returns a path plus at most 5 lines.
- Plan unit is list-price dollars because the steps mix four models (weighted tokens of different models do not add up).

--- 2026-12-10T16:30:55+00:00 ---
Make It Go choices (orchestrator, resume 1; recommended option taken, no card):
- Step 3 solvers started as soon as each family was built (overlapping step 2), to use free subagent slots. All 8 solvers agree with the graders on 192/192.
- Step 8 (tier4tools) builders start while the step 5 probe runs: they do not depend on probe results. Split: one framework builder (build4t.py, grade4t.py, layout, TASKS.md; opus/high) and one builder per family module, each writing generator + verifier + reference solver: P1 SUBSET and P3 FACTOR opus/high, P2 PACK and P4 LATIN sonnet/medium.
- The old session reported two skill defects: handover.py session_status() cannot read the real get_session shape (nested "ccr", prefixed SESSION_STATUS_* values), and handover files plus .claude/settings.json are untracked in a public repo while a stop hook asks to commit untracked files. Interim: kept out of git via .git/info/exclude (local, nothing pushed). Fix (handover.py + selftest_handover.py, handovers/ folder writes its own .gitignore) delegated to a sonnet/medium subagent now. Whether .claude/settings.json should ever be committed stays an open question for the user.
- The prompt-reminder hook (--hook-choice project) was refused by the permission classifier in this container; setup was restored with --hook-choice no. gate and log print the same alerts.
- TRACE was not re-probed in step 5 (already MEASURED in step 1 on the same instances).

--- 2026-12-10T18:23:56+00:00 ---
Step 6 re-base (Make It Go, recommended option taken), by size only, via OFFSET in tests/tier4-ladder/ladder.py (ladder level L = family level L + offset; the family tables are unchanged, so every ladder level reuses a verified family instance):
trace +2 (Haiku low breaks at family L6 = ladder L4), count +4 (family L8 = ladder L4), slide +3 (family L8 = ladder L5; the puzzle tops out at d=31), order +4 (family L9 = ladder L5), join +2 (family L7 = ladder L5; ladder L8 = 5,780 log lines, about 110k tokens ESTIMATED), logic +7 (family L12 = ladder L5; ladder L8 = family L15, 10x9 grid; L16 does not generate in 120 s).
induce +3 and spec +4: Haiku 5.5 low passes every level that can be generated (INDUCE to family L11, d=7; SPEC to family L12, 839 rules; MEASURED 2/2 each). These two do not separate Haiku low at feasible sizes. They stay in the suite as the top of the generable range, and the finding is reported, not tuned around.
Step 7 then probes only where it can separate: Sonnet 5.5 medium reps 1-2 with the stop rule on all eight families (the stop rule ends a family after 2 failed levels, so passing families cost 8 calls per rep), Opus 5.5 high rep 1 from the level below Sonnet's horizon. No Fable, no Max.
