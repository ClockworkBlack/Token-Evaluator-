# Mass upgrade design (token-budget-runner)

All new code: Python 3.8+ standard library only, in `skill/token-budget-runner/scripts/`. Every script has `--help`, plain-English output by default, `--advanced` for technical detail, `--json` for machine output. Repo root: /home/user/Token-Evaluator-. Existing scripts: tbr.py, token_counter.py, statusline_logger.py, selftest.py (70 checks; extend it, never break it).

## Where state lives (always the user's own)

- All Time folder: `$TBR_HOME`, else `~/.claude/token-budget-runner/`. Holds `prefs.json`, `calibration.json`, `history.jsonl`, `charts/`, `evals/`.
- Project folder: `<project>/.tbr/` (project = git root of cwd, else cwd). Holds `prefs.json` and project data. On first write, create `<project>/.tbr/.gitignore` containing `*` so nothing there is ever committed or pushed back to anyone's repo (friends who clone the skill repo keep their data local).
- `logs.location` pref: `home` (default, All Time folder), `project` (.tbr/), or an absolute path the user picks. Nothing is ever written into the skill's own folder or the skill repo.

## prefs.py

`prefs.py get KEY | set KEY VALUE [--scope project|alltime] | list | reset KEY [--scope ...] | where`
Resolution: project > All Time > built-in default. `list` shows each value and where it came from ("this project", "All Time", "built-in"). Scope words in user text: "All Time" (capital A and T) and "this project". Import API: `load(cwd=None) -> dict`, `get(key, cwd=None)`, `set_(key, value, scope, cwd=None)`.

Keys and built-in defaults:
| key | default | values |
|---|---|---|
| display.unit | usage_percent | usage_percent, tokens, credits, dollars (falls back to tokens, labelled, when no calibration exists) |
| display.advanced | false | true/false |
| display.verbosity | normal | normal, less |
| budget.default | normal | normal ("just use normal amount") or e.g. "40%", "2M", "$5" |
| budget.reserve | 10% | percent |
| visuals.mode | ask | ask, always, off |
| visuals.chart.<function> | (from charts catalog default) | chart id |
| compare.after_task | ask | ask, on, off |
| compare.models | ["claude-sonnet-5-5:medium","claude-opus-5-5:high","claude-haiku-5-5:low"] | list of id:effort |
| report.summary | on | on, off |
| calibrate.auto | on | on, off (PREVIEW, in testing) |
| tips | on | on, off |
| sessions.auto_open | ask | ask, on, off |
| sessions.auto_switch_model | ask | ask, on, off |
| tests.auto | ask | ask, on, off |
| checkin.interval | off | off or N + m/h/d/w/mo |
| make_it_go | false | true/false: skip every question, use saved defaults |
| logs.location | home | home, project, /abs/path |
| plan.name | unknown | pro, max5, max20, team, enterprise, api, unknown |

## units.py (conversion and readable display)

- Prices from `models.json` (`price_per_mtok`: input, output, cache_write_5m, cache_write_1h, cache_read).
- `cost_usd(usage, model)` list price. `effective_tokens(usage)` = input + cache_write*2 (1h) or 1.25 (5m) + cache_read*0.1 + output*5 (same weights as tbr.py).
- Usage %: from `calibration.json`: readings `{time, window: "5h"|"week", percent, effective_tokens_measured}`; ratio = delta% / delta effective tokens per window, median of the pairs. `tbr.py calibrate --percent P --window 5h` (or statusline log) adds a reading. No ratio yet: show tokens and say "add one /usage reading to see %".
- Credits: Anthropic extra usage / API credits are billed at API list price, so credits needed = list cost in USD. Show "about N credits (≈ $N at API list price)". Credits to buy for a goal = max(0, estimated cost - what remains of the plan window converted via the usage ratio).
- `show(amount, kind, prefs)` -> readable string in the preferred unit. Dollars stay dollars for list prices. Rounding only at display.
- Advanced view adds raw token columns, cache split, weights, ratio source and confidence interval.

## stats.py

Wilson 95% CI for pass rates; Fisher exact two-sided p for 2x2; Mann-Whitney U (normal approximation with tie correction) p for token/time samples; bootstrap 95% CI for a median (seeded). `significant(a, b, kind)` returns (bool, p, plain-English sentence). Calibration and auto-switch change a choice only when p < 0.05 and n >= 5 per side; otherwise they say "no significant difference yet (n=…)".

## evaluate.py (model x effort evaluation)

- Runner `cli`: `claude -p <prompt> --model <id> --effort <level> --output-format json`, run in a fresh empty temp dir, no tools needed (answer in the reply). Parse `usage` (input_tokens, cache_creation_input_tokens, cache_read_input_tokens, output_tokens, output_tokens_details.thinking_tokens), `duration_ms`, `duration_api_ms`, `total_cost_usd`, `modelUsage` (actual model used: flag when it differs from the requested id, e.g. claude-opus-4-1 silently runs claude-opus-5-5). Runner `api` (only if ANTHROPIC_API_KEY): Messages API via urllib, same record shape.
- Suites: `tier1` (tests/tier-round1/TASKS.md + grade.py), `tier2` (tests/tier-round2), and `custom`: `--task "text"` or `--task-file`, graded by `--check "<shell cmd reading answer.txt>"`, `--expect "<exact text>"`, or `--judge <id:effort>` with a rubric (judge record kept separately).
- Matrix: `--models all|current|id,id --efforts all|low,high --reps N --parallel K`. Unknown/future ids pass straight through (catalog not required).
- Records: one JSON line per run in `<evals dir>/<run-id>/runs.jsonl`: model, actual_model, effort, suite, rep, pass, total, usage..., thinking, duration_ms, cost_usd, effective_tokens, error.
- `evaluate.py summarize <dir>`: per config pass rate + Wilson CI, median effective tokens, median time, list cost; pareto front; recommendation per task type = cheapest config whose pass rate is not significantly worse than the best (Fisher p >= 0.05) -> `routing.json`.
- `evaluate.py estimate --models … --efforts … --suite …`: cost/time of a planned matrix before running, from earlier runs (or pilot).

## Charts (charts.py): 3 per function, 1 default + 2 alternates, standalone SVG in an HTML page

| function | default | alt 1 | alt 2 |
|---|---|---|---|
| spend over time | line | stacked area by model | bars per span |
| model what-if comparison | sorted horizontal bars | dot plot with range | grouped bars by effort |
| model x effort evaluation | heatmap (pass rate, cost label) | cost vs pass scatter with pareto line | small-multiple bars |
| budget status | progress/bullet bar | donut | burn-down line |
| estimate vs actual | paired bars | predicted vs actual scatter with diagonal | error over time line |
| usage by project (audit) | horizontal bars | treemap | stacked bars by week |
| energy comparison | horizontal bars | dot plot | grouped bars |

Preview gallery shows up to 3 charts side by side, "show more" expands. Custom chart: user describes it -> render -> show preview -> then ask to save; saving sets `visuals.chart.<function>` in the chosen scope.

## report.py / audit

- `report.py whatif`: from the finished task's measured usage, project tokens, usage %, credits, energy (rough, labelled) and time for other model:effort configs using per-config ratios from eval data (output and thinking multipliers, duration per output token).
- `report.py summary`: after-task report: spend, time, steps, estimate accuracy, what-if, comparison with the user's usage before the skill (history before first use) and with no-skill baselines, tips.
- `token_counter.py audit`: usage across projects, discrepancies (counter vs statusline % jumps, duplicate rows, sessions with unusual tokens/request, requested vs actual model), tips.

## Orchestration (SKILL.md + tbr.py helpers)

One orchestrator session. Child sessions named `<project> · step N <short name> · <model>/<effort>`. Each child gets the branch, the handoff folder and the step number; ledger records session id, branch and step. Check-backs via scheduled one-shot messages at the estimated finish time, never polling. `sessions.auto_open=on` lets Claude open sessions with the chosen model/effort without asking (this project or All Time).
