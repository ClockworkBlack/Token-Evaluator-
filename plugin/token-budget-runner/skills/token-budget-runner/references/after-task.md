# After the task: report, what-if, summary, charts and error gaps

## The report (every task, both modes)

`tbr.py report` after every task: per-step estimate against actual, usage in the user's unit, time estimated against actual, plan usage (weekly % before, after and change; the 5-hour window, or "5-hour: not reported by this account"), and in Interactive the user's verdict. `--json` gives `usage`, `time` and `plan_usage`. Label each figure MEASURED or ESTIMATED, and say other sessions on the account also move plan %. Make It Go skips it only when the user saved `report_after_go never`.

## Ways to close error gaps toward 0% (`report.py gaps`)

`report.py gaps --root R --evals DIR` (add `--less`, `--advanced`, `--json`) reads what was measured and lists each error with its size and the strongest fix:

| Gap | Measured from | Fixes, strongest first |
|---|---|---|
| Task failures | evaluation runs (Wilson 95% range) | script checks for anything a script can verify; a golden set run on every change; a second model as reviewer; human verification of a sample; raise the tier one step |
| Estimate vs actual | the task's ledger, evaluator history | calibrate from 3 or more finished steps; gate on `high`; re-estimate after step 1 |
| Sample size | runs per setting | more verified runs until the upper end of the range is under the target (rule of three: 0 misses in n means up to 3/n) |
| Plan % rounding | whole-percent readings, other sessions | decide on measured tokens; trust plan % only for changes of 5 points or more |
| Energy | per-family guess | cannot be closed here; always labelled rough |

`report.py gaps --scaffold DIR` writes a starter golden-set kit: `cases.jsonl`, `check_golden.py` (runs the cases through `evaluate.py`; `--validate` checks the file with no model calls), `human_review.md` (a sheet for a person to verify a sample) and an optional CI workflow that runs only when the repo variable `GOLDEN_ENABLED` is `true`. Ask before creating a repo or turning on CI; in Make It Go, write the kit into the task folder only. No test proves 0%: quote the upper end of the range. Show gaps after a task with `prefs.py set x.gaps.after_task on --scope project|alltime`.

## Optional extras

Each of these is optional. Ask once; when the user answers, offer to keep the answer for "this project" or "All Time" (`prefs.py set ... --scope project|alltime`), and do not ask again. In Make It Go mode, ask nothing: use the saved answers.

## What-if comparison (`compare.after_task`)

Question: "Want to see what this task would have used on another model or effort?" Options: yes, just this time / always / never.

- Run `report.py whatif --usage-json '<this task's usage>' --model <id> --effort <level> --duration-ms <time taken>`. Without `--compare` it uses `compare.models` from prefs. The usage comes from `token_counter.py session --json` or the explain-usage totals.
- It shows, per model and effort: tokens, usage %, credits and time. Energy is an optional advanced column, off by default: add `--advanced` or run `prefs.py set display.energy on` (this project or All Time). Whenever energy is shown it is labelled a rough estimate (a per-family guess in `models.json`, not a measurement), including in the energy chart and in JSON output (`energy_note`).
- Choosing what to compare, two ways:
  - Typed: the user names it ("sonnet 5.5 at high", "opus-5 max"). Pass it as `--compare claude-sonnet-5-5:high,...`.
  - Picked: first list the families from `models.json` (`families`: Haiku, Sonnet, Opus, Fable). After a family is picked, list its revisions, newest first, plus "Back to families". Then the efforts (low, medium, high, xhigh, max), plus "Back". Use the question tool where there is one, else a numbered list.
- Keep it light: one question per level, at most 4 options plus Back; offer "type it instead" on every level.
- Offer to save the chosen list as `compare.models`.
- Without evaluation data the what-if falls back to price only and says so. Say how many runs each projection rests on.

## Summary report (`report.summary`, on by default)

`report.py summary --root <task folder>` (add `--less` for 5 lines, `--advanced` for technical columns). It shows spend, time, steps, estimate accuracy, the what-if, a before/after comparison with the user's usage before the skill (history from before first use) and with no-skill baselines, and tips. `tbr.py report` still writes the per-step estimate-against-actual table (gate G5 material).

## Charts (`visuals.mode`)

Ask once, at the end of a task: "Show it as a chart? always / never / just this time". `always` and `never` are saved (`visuals.mode always|off`), with the scope the user picks. Then:

1. Pick the function: spend_over_time, model_whatif, model_effort_eval, budget_status, estimate_vs_actual, usage_by_project, energy_comparison. Each has 1 default and 2 alternates: `charts.py types --function F`.
2. Draw the saved default (`visuals.chart.<function>`, else the catalog default): `charts.py render --function F --data data.json --out <file>.html --text`. Input shapes: `charts.py shapes`.
3. Show the preview first: open or link the file, and print the `--text` table and takeaway (terminals, phones). Only after the user has seen it, ask whether to save it.
4. "Show me the other options": `charts.py preview --function F --data ... --out ...` puts up to 3 charts side by side; `--all` expands "Show more".
5. A chart the user describes ("a donut of cost by model"): `charts.py custom --spec '<spec>' --data ... --out ...`, show the preview, then ask to save.
6. "Make that my default for this": `charts.py save-default --function F --chart <id>` (or `--spec` for a custom one) `--scope project|alltime`. The alternates can be made the default the same way. Once saved, do not ask again.
7. Make It Go with `visuals.mode always`: draw and show the saved default automatically, no questions.

Charts are saved under the user's own folder (`$TBR_HOME/charts/` or `.tbr/`), never in the skill repo. Values follow `display.unit`; plain labels by default, technical detail only with `--advanced`.

## Credits and time

- Credits to buy for a goal: `report.py credits --estimate-tokens N --model ID [--remaining-percent P]`. Credits are billed at API list price. Show the credit figure beside every estimate the user will act on.
- Time: `report.py eta --turns T --model ID --effort E`, beside every estimate.
