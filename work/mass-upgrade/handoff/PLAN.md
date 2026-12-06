BUDGET normal amount (plan limit; no plan % reading available in this cloud session -> gate on weighted tokens, 4,000,000 effective, checkpoint every step) | RESERVE 10% + 600k context re-write | SPEND SOURCE token_counter.py session (MEASURED), subagent spend ESTIMATED
SESSION opus/medium (CLAUDE_EFFORT=medium) | NEEDS C (design + SKILL.md done in-session; note: below C's "high" effort, mismatch noted)
# | step | tier | model/effort | est high | done when
0 | setup | - | - | 2 requests | request.md saved
1 | models.json catalog | B | sonnet/medium | 1.5M raw | json valid, 14 models
2 | prefs.py (scoped defaults: project / All Time) + display units (dollars to usage %, tokens, credits) | B | sonnet/medium (test-checked) | 3M raw | selftest prefs checks pass
3 | evaluate.py model x effort harness (claude -p runner, API runner, suites, custom task, stats) | B | sonnet/medium | 3M raw | dry-run + 1 live run graded
4 | pilot eval (3 configs) -> cost per run -> user card on full matrix | A | haiku/low (scripted) | 1M raw | pilot results.json
5 | full eval matrix -> defaults/routing.json | A | haiku/low (scripted) | per user choice | grade files + routing.json
6 | charts.py (3 charts per function, preview gallery, custom save) | B | sonnet/medium | 3M raw | SVGs render, screenshot ok
7 | report.py (what-if compare, energy, credits, time, before/after, tips) + usage audit across projects | B | sonnet/medium | 3M raw | selftest checks pass
8 | orchestration helpers (session names, check-in schedule, auto-open prefs) | B | sonnet/medium | 2M raw | selftest checks pass
9 | SKILL.md rewrite (setup cards, Make It Go, less verbose, budget on the fly, calibration preview) | C | opus/high | 1.5M raw | tbr plan/selftest pass, review
10 | README + docs/platforms.md + privacy (.gitignore, user-owned logs) | B | sonnet/medium | 2M raw | links resolve, steps present
11 | full selftest, package dist, commit, push | A | haiku/low | 0.8M raw | 0 failed, push ok
TOTAL ~22M raw high (weighted ~3.5M) | FITS unknown without a plan % reading -> handoff after any step if gate stops
