# Reports

The reports and charts made across this project's sessions, gathered in one place on `main` (2026-12-12). Each file is a copy of what its session wrote; the source branch and commit are given, so the full record (scripts, raw data, answers) stays where it was made. None of those branches is merged into `main` yet.

Every figure carries its label: **MEASURED** (from logs, run records or plan readings), **DERIVED** (arithmetic on measured figures), **ESTIMATED** or **INFERRED**. Dollars are list-price usage, not money billed. The HTML pages are self-contained (inline SVG, no network): open them in any browser.

## Contents

| Folder | What it reports | Source (branch, commit) | Data dates |
|---|---|---|---|
| [`hardest-evals/`](hardest-evals/) | The hardest suites (tier 4 ladders, tools suite, shared hard tasks), plan usage, and the chart pages below | `claude/tender-brahmagupta-vrjbk7`, `adf4262` | 2026-12-06 to 12 |
| [`single-task-baseline-600-runs/`](single-task-baseline-600-runs/) | 600 runs: ten single tasks from L1 to L10, four models, five efforts, 3 runs each; tokens, cost, pass rates | `claude/eager-galileo-9g5zpo`, `b8fc529` | 2026-12-10/11 |
| [`pricing-and-token-counts/`](pricing-and-token-counts/) | The counter's prices and token counts checked against Claude Code's own cost on real sessions | `claude/magical-ritchie-mm5f44`, `5aa09ff` | 2026-12-10 |
| [`harder-suites-verification/`](harder-suites-verification/) | Verification run of the tier 3 suites | `claude/charming-galileo-bpej0j`, `fff5163` | 2026-12-10 |
| [`plan-calibration-updates/`](plan-calibration-updates/) | Plan calibration (Pro, Max, Ultra), the Fable weekly limit, 17 corrections and their applied log (Update 3) | the update folders: base `ccr-67329ae2-cwx5pb`, Update 1 `claude/brave-albattani-ej8h5e`, Update 1b `claude/eager-brahmagupta-eafxl0`, Updates 2 and 3 `claude/tender-brahmagupta-vrjbk7` | 2026-12-06 to 12 |

Shared outside the repo (private claude.ai pages, open to the owner): the slide deck "Tokens per task" (one slide per hard task, 17 slides), https://claude.ai/artifact/4YdY9yrsvLD6pktkivFStB, and the model scorecard, https://claude.ai/artifact/9s3keeTGKv7r5MNo1TpHy4.

## The chart pages (`hardest-evals/charts/`)

Drawn with the skill's own `charts.py`; the data scripts are `work/hardest-evals/charts/make_*.py` on `claude/tender-brahmagupta-vrjbk7`. Hollow dot = advertised list price; red square = a failed or timed-out run.

| Page | Shows |
|---|---|
| `performance.html` | Pass rate of each model at each effort on every single task (lines and bars); easiest (L1 sum), medium suite (L3-L6) and hardest (L10 sql-engine); why runs failed |
| `token-cost.html` | Average token cost (cost / every token read and written): per model and task, per model and effort, per model overall, per effort and task, and per effort and task for each model |
| `reading-removed.html` | Each run's cost split into reading (input + cache) and writing (output) at list prices; price per output token with reading removed against the advertised price |
| `output-tokens.html` | Raw output tokens each model writes at each effort, easiest to hardest task, all-time models |
| `baselines.html` | Price per token, tokens and cost on the easiest and hardest single task, modern and all-time models, every effort |
| `most-basic-task.html` | The "explain" bench task (one prompt, one request): tokens, price per token, price per run |
| `tokens-per-task.html` | Raw tokens spent per task by each model at each effort |
| `all-models-and-efforts.html` | All 14 model versions recorded (easy suites): price per token against the advertised price, price per task passed |
| `price-per-token-by-tier.html` | Price per token on the most basic task, the hardest task and the Easy / Medium / Hard / Extreme tiers |
| `price-and-ultra-usage.html` | Per task: price per passed task and price per token at each effort, with Ultra account usage |
| `steps-example-*.html` | The skill's new `token_counter.py steps` (reading and cache request by request) on a real session and a real subagent |

`earlier-charts/` holds the first rounds (failures and prices, task grids, price per token); `plan-usage/` the plan-usage heatmaps (Pro, Max, Ultra; session, weekly and Fable limits).

## What the reports say, in short

- **Writing costs exactly the advertised price.** Priced at list rates, each run's token counts rebuild its recorded cost (median ratio 1.000 on 1,300+ runs; cache writes at the rate the log records). With the cost of reading removed, every model's price per output token is within -5% to +6% of its list price on every task (MEASURED, `reading-removed.html`).
- **Reading is most of the bill on short tasks and tool tasks.** About 96% of the cost on L1 sum (the model writes about 9 tokens), a third to over three quarters on tasks that re-read a growing context, 2-15% where the model writes one long answer. Cache reads cost 1/20 of the input price on Sonnet and Opus 5.5 (MEASURED).
- **Average token cost, all tokens counted:** Haiku 5.5 $0.031, Sonnet 5.5 $0.50, Opus 5.5 $1.18, Fable 5.2 $3.21 per 1M tokens over the 600 single-task runs (MEASURED, `token-cost.html`).
- **Pass rates:** 534 of 600 single-task runs passed. L1 sum 60 of 60; the medium suite (L3-L6) 231 of 240; L10 sql-engine 41 of 60, where almost every failure at xhigh and max effort was a timeout at the 2,400 s limit, not a wrong answer (MEASURED, `performance.html`).
- **Effort mostly changes how many tokens are written,** not the rate: on sql-engine Opus wrote about 33k output tokens a run at low and about 270k at max (MEASURED, `output-tokens.html`).
- **Plans:** Free, Pro ($20), Max ($100, formerly Max 5x) and Ultra ($200, formerly Max 20x) as published; Ultra's weekly point measured at about $20.8 (Sonnet) and $25.6 (Opus) of list-price usage, possibly up to about half too high; Haiku's plan rate was never measured; Ultra has a weekly Fable limit (`plan-calibration-updates/`).

## Caveats

- One account, mostly one to three runs per setting: indicative, not laws.
- Ultra % on the chart pages is a conversion at the measured Ultra rates (Sonnet and Opus shown as a range up to 2x, Fable as an upper bound, Haiku not measured), not a reading taken during those runs.
- The account first labelled "Ultra" in older records was account A, the plan before Pro (`plan-calibration-updates/Update 1b/corrections.md`, item 2; applied in Update 3).
- Older model versions (Haiku 4.5, Sonnet 4.6 and 5, Opus 4.5 to 5, Fable 5 and 5.1) were run only on the easy suites, never on a single task or the hard ladders.
