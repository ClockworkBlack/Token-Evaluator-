# Baseline evaluator

`scripts/evaluator.py` measures the account rather than one task. It answers four questions:

1. What is one percent of each plan window (5-hour, weekly, any other) worth in tokens and list-price dollars on this account?
2. Does a fixed task cost more or less than it did last month?
3. How do plans (Free, Pro, Max, Ultra, Team...), models and effort levels compare on the same work?
4. What was used, when, as far back as the logs reach?

Everything is written to the data folder (`$TBR_DATA_DIR`, else `~/.claude/token-budget-runner`): `statusline.jsonl` holds every plan reading, and `history/*.jsonl` holds the account snapshots, calibrations, benchmark runs and task reports. Nothing personal is stored: no e-mail, account or organisation ID, prompt text or file contents.

Commands that start Claude Code sessions spend real usage. These are `calibrate`, `bench` and `account --probe` (one small Haiku request).

## 1. Label the account

```
python3 scripts/evaluator.py account --plan pro --probe
```

Nothing on the computer says which plan an account is on, so you label it once: free, pro, max-5x, max-20x, ultra, team, enterprise or any other name. The label is stored with every later record, which lets `compare --by plan` put the plans side by side. `account` prints:

- the windows this account reports, with use, reset time and status;
- the overage status;
- the context window and output limit of each model used so far;
- how far back Claude Code keeps its logs (`cleanupPeriodDays`, 30 days unless changed);
- how many calibrations and benchmark runs exist.

Plans differ in which windows they report. The Ultra-labelled account this was built on reports only `seven_day`. Others report `five_hour` as well, and the scripts handle any window name Claude Code sends.

## 2. What one percent is worth

The free way is `evaluator.py percent`. It finds every whole-point step in the readings you already have and adds up the local usage between the two moments the reading ticked over. It reports a range, from requests certainly inside to requests possibly inside. A step is hidden as too coarse (`--coarse` shows it) when nothing is certainly inside it, or when what may be inside exceeds what certainly is by more than 25%. `--save` files the results in history. `--detail` lists, under each point, the tokens, weighted tokens, thinking tokens and dollars by model and effort, so you can see what filled that percent.

The active way is `evaluator.py calibrate --points 1`:

- It runs a fixed agentic workload (Sonnet, low effort, by default) on several workers until every window has moved one full point between two ticks.
- It then measures that point the same way.
- It uses about 1 to 2 points of each window: the partial point it starts in, plus the one it measures.
- It stops early at `--max-usd`, `--max-minutes`, a limit status other than allowed, or `--stop-at` percent.

Readings move in whole percents and count usage from every platform on the account. Only Claude Code's usage on this computer is in the logs, so:

- Calibrate while Claude chat, other computers and other sessions are idle.
- Read the line "calibration units finished inside it". It gives the share of the measured point that the calibration itself spent. Well under 100% means something else was spending too.
- Usage elsewhere makes the reading climb faster than the local logs explain. A figure per point is therefore a lower bound when such usage was present.

### Other usage you can see: `external`

When you can read another source's running total (a cloud session's record, another computer's `token_counter.py session --spent`, the apps' explain-usage totals), record it before and after:

```
python3 scripts/evaluator.py external add --source laptop --usd 41.20
python3 scripts/evaluator.py external add --source cloud-session --json - < record.json   # a pasted session record; its updated_at is used as the time
python3 scripts/evaluator.py external list
```

`percent` then adds each source's usage to each point. A cumulative total is only known at the moments it was recorded, so for every point it takes the source's usage between the snapshots nearest inside the point (certain) and nearest outside it (possible). A point that no pair of snapshots brackets is marked **NOT COVERED: its usage there is unknown**, and the figure is a lower bound. A session's record refreshes its totals only when it finishes a turn, though its update time also moves for other changes. So snapshot it when the totals move, and take plan readings often (`--whole` below). A later snapshot with unchanged totals is refused, since the usage since the last refresh is unknown, not zero; `--idle` records it when the source really was idle.

### A whole stretch: `percent --whole`

When readings are frequent but a source only updates now and then, single points are too coarse. `percent --whole` measures from the first tick to the last in each reset period: one figure over several points, with the same certain and possible range. `--save` files it as "observed-whole".

### Mid-session drill-down: `sessions`

```
python3 scripts/evaluator.py sessions --since 5h
python3 scripts/evaluator.py sessions --session current --recent 30
```

The first lists each session's usage since the given time, its share of the local total and its share of the plan points the reading moved over that time. The second gives one session's spend, its rate over the last `--recent` minutes, and the time until the plan reaches `stop_at_plan_pct` at that rate. It reads the logs as they are, so it works while the session runs; nothing has to start idle.

### Figures from elsewhere: `calibration`

```
python3 scripts/evaluator.py calibration add --window seven_day --usd-per-point 9.50 --plan pro --model sonnet
python3 scripts/evaluator.py calibration import figures.csv    # columns window, usd_per_point, plan, model, effort, note (or a JSON list)
```

### The calibration model: automatic

`calibration_model.json` in the data folder holds, per window, the median, lowest and highest dollars per point; how many points it used; whether they are lower bounds; the figure by workload; and a per-model fit (non-negative least squares over the points' usage by model, marked "does not fit" when points disagree by more than 15%). It also holds the task-estimate correction (median measured ÷ estimated over finished steps, applied once there are 3, bounded 0.5 to 3) and the characters per token.

It is rebuilt after every `percent --save`, `calibrate`, `calibration add` or `import`, and task report, with no command to run and no permission asked. `tbr.py gate --unit points` and `tbr.py estimate` read it on their next run. `evaluator.py model` prints it. Points fully covered by external snapshots are preferred once any exist.

**What a point buys depends on the work.** On the account tested, one weekly point was at least $25.75 of mostly Sonnet (low effort) agentic work. Points spent on mixed Fable, Opus and Sonnet work were at least $7 to $16. No single dollar rate fitted all six points, even per model. A second session on the account, unrecorded at the time, was spending throughout, so all six are lower bounds; whether the plan also weighs models differently from list price, the data could not tell. Calibrate with the models you actually use (`--model`, `--effort`, `--workload agentic|output|input`), one model at a time when you want to know how the plan weighs each. `compare --by plan` keeps workloads apart.

## 3. Month-to-month baseline

```
python3 scripts/evaluator.py bench --models haiku,sonnet --efforts low,medium --repeat 3 --run 2026-12
python3 scripts/evaluator.py compare --period month
```

`bench` runs ten fixed tasks, from very simple to extremely hard (`evaluator.py bench --list` prints them):

| Level | Task | What it is | Tools | How it is graded |
|---|---|---|---|---|
| 1 | sum | one addition | no | the number |
| 2 | sort-words | ten words in alphabetical order | no | the exact order |
| 3 | explain | a ~400-word explanation | no | length between 250 and 650 words |
| 4 | definition | revenue from a file with a data dictionary | yes | the answer must follow the dictionary |
| 5 | bugfix | two bugs in a small module | yes | hidden tests must pass |
| 6 | csv-merge | three seeded CSV files merged and totalled | yes | totals to the cent |
| 7 | ledger | final balances from 286 ledger rows under seven rules, three of them order-dependent, worked out with no tools | no | every balance to the cent, and both counts |
| 8 | longest-regex | a regular-expression engine for a rule book of its own (leftmost, longest, a fixed way to divide the match), which no library implements | yes | about 700 hidden cases, all right, and 14 patterns with exponentially many ways to match inside a time limit |
| 9 | inventory (extreme) | stock kept in lots, first in first out, over 480 events: partial lots, returns, scrapping, repricing with rounding, rejected sales, profit with fees; worked out with no tools | no | units and value of each product, the profit and the rejections, all exact |
| 10 | sql-engine (extreme) | an in-memory SQL query engine (joins, grouping, three-valued NULL logic, ordering, limits) that gives what SQLite gives, written without SQLite | yes | 520 hidden queries on hidden tables, every row, value and type right |

Levels 3 to 6 are the original four tasks (suite v1); their text and hashes are unchanged, so earlier baselines
still compare. The other six are suite v2 (`scripts/bench_suite2.py`), which also holds two spare tasks
(sessionize and exprcalc) that run only when named with `--tasks`. Before any model ran, `selftest_bench.py`
checked each new grader: a reference answer passes, and wrong answers of the kinds the task is built to catch fail.
The levels were set from measured runs, not from a guess (RESULTS.md section 16): the first two candidates for
the top were passed by Haiku at low effort, and the next two by Sonnet at medium, so they became levels 7 and 8
and larger tasks took levels 9 and 10.

### Suite v3: a sharper level 4 and level 5, and levels 4 to 6 without tools

In the December baseline every model passed level 5 (`bugfix`, 60 of 60 runs) and all but Haiku passed level 4
(`definition`, 51 of 60; Haiku passed only at xhigh and max). A task that everyone passes cannot separate models,
and a pass or fail says nothing about what a failed run got wrong. Suite v3 (`scripts/bench_suite3.py`) adds two
spare tasks that fill those two levels with work that is graded in parts:

| Level | Task | What it is | Tools | How it is graded |
|---|---|---|---|---|
| 4 | definition-audit | audit Q1 2026 revenue from 265 invoice rows, 26 credit notes and monthly exchange rates, under a data dictionary of 12 numbered rules and a changelog that changes how credit notes are dated | read, search, `python3` | eight figures (invoices counted, billed net, recognized, credit notes, three months, the quarter), each exact to the cent; the run passes when all eight are right, and the grader says which were wrong and which known mistake produces that pattern |
| 5 | bugfix-library | fix eleven seeded bugs in a small package (`invoicekit`: money, business days, late fees, monthly summaries) from its README; two bugs show in the visible tests, nine do not | read, edit, write, search, `python3` | fourteen hidden checks, one per bug plus the visible tests, a regression check and a check that README and visible tests were left alone |

They run only when named, so `--tasks all` is still the ten baseline tasks and a month-to-month baseline is
unaffected. `--tasks ladder2` runs the same ten with the two new tasks in place of `definition` and `bugfix`.
The originals are kept unchanged (their hashes are the same), so earlier baselines still compare; the new tasks have
their own hashes and are compared only with themselves.

**The same levels without tools.** Levels 4, 5 and 6 are the three middle tasks that use tools. Each has a spare
version with no tools at all (`--tasks notools`): every file is pasted into the prompt and the model works the answer
out by reasoning, as in the baseline's ledger and inventory tasks.

| Level | Task | What it is | How the answer comes back | How it is graded |
|---|---|---|---|---|
| 4 | definition-audit-notools | the audit of `definition-audit` on its planted cases only: 66 invoice rows and 17 credit notes, with the same dictionary, changelog and rules | one JSON object in the reply | the same eight figures, each exact to the cent, and the same diagnosis of known mistakes |
| 5 | bugfix-library-notools | the package of `bugfix-library`, pasted in with its README and visible tests; the bugs are found by reading | the complete corrected source files, each in a fenced block whose first line is `# file: path` | the same fourteen hidden checks, run on the package with the reply's files over the buggy one |
| 6 | csv-merge-notools | `csv-merge`'s own three files (60 rows each, some with no units and some with padded prices) | one JSON object in the reply, a revenue per region | three figures, each exact to the cent (`csv-merge` accepts a cent of error) |

The data, the documents, the checks and the tolerances are those of the tool versions, so a difference between a task
and its no-tools version is the tools. The audit is the one exception: a hand-worked audit of 265 invoice rows is a
different class of task (the baseline's no-tools ledger, 286 rows, took a median of 25,000 output tokens a run), so
the no-tools audit keeps the planted cases, with every rule and all 21 known mistakes still
mattering (checked by the selftest). A reply is read leniently where the task does not depend on form: the answer may
be fenced, inside another JSON object or have its numbers as text, and a file block may be named by a first-line
comment, a heading or the text before it; blocks for `README.md` and `test_visible.py` are ignored (the grader keeps
its own copies), a block that names no file is ignored, and the last block for a file counts. A file given in part
(some functions missing) breaks the package, and the note names what is missing; a diff is not applied.

**How they are kept fair.** Every behaviour that is graded is written in the task's own documents, and the
selftest (`selftest_bench3.py`) checks it from the other side:

- every seeded bug is shown to matter: a copy of the correct package with only that bug in it fails exactly the check
  built for it (and the visible tests for the two visible bugs), and the package with all eleven fixed passes all
  fourteen checks;
- every rule of the data dictionary is shown to matter: 21 known mistakes (counting repeated invoice ids wrongly,
  matching the status as text, counting internal or test accounts, using local dates, rounding half-even, not
  spreading annual invoices, applying credit notes in the wrong month or at the wrong rate, and so on) each change
  at least one figure and no two give the same answers;
- the audit's reference answers are worked out twice, by two independently written programs, and agree; the
  package checks compare against references that are separate from the package;
- the behaviour is graded, not the code: any correct fix passes (a second, independently written package passes all
  fourteen checks), and any method of working out the figures passes;
- the README examples and the dictionary's worked examples are true (checked by running them).

**What a run records.** Rows of these tasks carry three more fields: `checks` (each check, true or false), `score`
(the share of checks passed) and `grade_note` (for example, "3 of 8 figures right; wrong or missing: recognized_usd,
revenue_2026_01, revenue_2026_02, revenue_2026_03, q1_revenue_usd; its figures match this mistake: recognizes an
annual invoice all in its own month"). `pass` is still all checks. `bugfix-library` is graded even when a
run times out or ends in an error, because the files it changed are on disk and the checks it already passes are
real. `bench` prints a table of passes by check after the usual summary, and `tests/live/evaluator/bench_report.py`
adds `score`, `checks_passed` and `grade_note` to `runs.csv`, a table of checks per task and a mean score by model
and effort to `summary.md`. Rows of the older tasks have none of these fields and the reports are unchanged for them.

**Status of the levels.** The probe `v3-cal-1` (MEASURED, `calibration/v3-cal-1/`: Haiku at low effort and Sonnet at
medium effort, 3 repeats, the five tasks, 30 runs, $1.47 of list price) read the levels by this rule: a task passed by
both settings every time, or by neither ever, does not separate them.

| Task | Haiku low passed (score) | Sonnet medium passed (score) | Level |
|---|---|---|---|
| definition-audit-notools | 1/3 (70%) | 3/3 (100%) | 4: MEASURED, separates |
| bugfix-library-notools | 2/3 (98%) | 3/3 (100%) | 5: MEASURED, separates narrowly (one check, `late_fee_cap`, 2/3) |
| definition-audit, bugfix-library, csv-merge-notools | 3/3 (100%) | 3/3 (100%) | do not separate: re-made as suite v4 below |

Haiku's misses on the no-tools audit were precision misses in figures exact to the cent, not refusals or timeouts. The
MEASURED levels hold for those two settings only; the levels of the three tasks that did not separate are replaced by
the v4 ones. Everything else above is checked offline (reference answers, planted traps, bug-by-bug checks, grader
formats and the whole `bench` path against a stub model). Without tools, expect a different shape of tokens from the
tool versions: in the baseline the no-tools tasks took one request and 25,000 (ledger) to 67,000 (inventory) output
tokens at the median, and the tool tasks (csv-merge, definition, bugfix) four to seven requests and 1,100 to 2,800.

### Suite v4: the three v3 tasks that did not separate, made again

`definition-audit`, `bugfix-library` and `csv-merge-notools` were passed by Haiku at low effort and Sonnet at medium effort
in every run of `v3-cal-1`. Under a new suite name (a task is never changed under its old one, and the v3 hashes stay)
`scripts/bench_suite4.py` makes each again, bigger and more structured, never in other words: the prompts of the audit and
the library task are the v3 words. All three are `spare`, so `--tasks all`, `ladder2` and `notools` are unchanged; run
them by name. Every size and every level here is **ESTIMATED** until the probe `v3-cal-2` has run them (Haiku low and
Sonnet medium, 3 repeats, 18 runs; the same reading rule).

| Level | Task | What changed from the v3 task (ESTIMATED level) | Checks |
|---|---|---|---|
| 4 | definition-audit-v4 | 626 invoice rows and 68 credit notes (v3: 265 and 26); 16 numbered rules (v3: 12): invoices under 5.00 net USD do not count, a quarterly plan spread over 3 months, a cap on the credit notes of one invoice by date, credit notes of zero or less ignored, test accounts left out only from a date in the changelog; 33 known mistakes (v3: 21); the same eight figures to the cent | the same nine |
| 5 | bugfix-library-v4 | 18 seeded bugs (v3: 11), two visible; seven new functions in four new modules (`terms`, `amounts`, `periods`, `ranking`) with the README as the spec; the eleven v3 bugs are unchanged | 21: one per bug, the visible tests, a regression check and `files_intact` |
| 6 | csv-merge-notools-v4 | three files of 180 rows (v3: 60), six regions named in a column (v3: three, one per file), one row in nine with no units and one in four with a padded price (v3: one in twelve and one in seven); no tools | six totals exact to the cent, and `answer_found` |

**Status of the levels (v3-cal-2, MEASURED, `calibration/v3-cal-2/`, 18 runs, $1.57 list price).** bugfix-library-v4
(Haiku low 0/3, mean score 95%; Sonnet medium 3/3) and csv-merge-notools-v4 (Haiku low 0/3, 62%; Sonnet medium 2/3, 95%)
separate the two settings: their levels 5 and 6 are MEASURED. definition-audit-v4 was passed by both every time (3/3 and
3/3) and does not separate; its no-tools form `definition-audit-notools` already does (v3-cal-1). See VERDICT.md there.

The same fairness rules hold, checked by `selftest_bench3.py`: a package with one bug fails exactly that bug's check; each
of the 33 known mistakes changes at least one figure and no two change them alike; the audit is worked out twice by
independent programs and the CSV totals twice by independent methods; any correct fix or method passes.

A run of many settings is long, so `bench` is built to be stopped and continued:

- every run is saved to `history/bench.jsonl` the moment it finishes;
- `--run NAME` names the run; the same command with the same name skips what is saved and retries what ended in an
  error (errors that are not the task's own, such as an overloaded API, go to `history/bench_errors.jsonl` and are
  never counted as results);
- one repeat of every setting is done before the next repeat starts, cheapest first;
- `--stop-at PCT` (default: the `stop_at_plan_pct` standard, 90) starts no new run once any plan window reads that
  percent or the account goes onto extra usage;
- `--timeout S` stops a run after S seconds and `--max-usd-per-run X` passes Claude Code's own budget cap; either
  counts as a failed run, with the tokens it spent. So does a reply that runs past the model's largest reply
  (`fail_reason: output limit`): that is the run's own ending, not an error to retry.

Each run records whether it passed, plus its requests, its tokens (fresh input, cache writes, cache reads and output, each counted separately, and their total), its thinking tokens (part of output), weighted tokens and list price, all read from Claude Code's own session log, with the split by model and effort when a run used more than one. Claude Code's own totals for the run are stored beside them (`claude_code_tokens`), so the two can be compared. It also records the model, the effort Claude Code actually logged, the context and output capacities, the plan label and the Claude Code version.

Each task has a hash of its prompt, files and permissions. `compare` compares only runs with the same hash, so a changed task never looks like a changed price.

`compare` puts each period beside the previous one. It says **CHANGED** when the difference is unlikely to be chance (permutation test on means, p < 0.05) and the median moved by 10% or more. It needs at least 3 runs in each period. Run the same `bench` command once a month, at the same settings.

Two kinds of change can happen, and the evaluator separates them:

- **A task takes more tokens.** `bench` shows it: requests, tokens and list price per run went up.
- **The plan's allocation changed.** `calibrate` or `percent` shows it: one point is worth fewer tokens than before, for the same workload. `compare --by plan` lists the per-point figures by month.

## 4. Comparing plans

Run `account --plan <label>`, `calibrate` and `bench` on each account, export each to the same folder or repository, then compare them all:

```
python3 scripts/evaluator.py export --to ~/token-data --label pro-laptop --git
python3 scripts/evaluator.py compare --by plan --data ~/token-data
```

For each plan and window this prints:

- the dollars, weighted tokens and raw tokens per point;
- how long a point took to spend at the calibration's pace;
- the size of the whole window in the same units;
- each benchmark task as a share of the window ("runs fill it").

## 5. History

`evaluator.py history` shows the oldest and newest log it can read and the usage by day and model. It also shows the daily maximum of every plan reading and what the history files hold.

Claude Code deletes logs older than `cleanupPeriodDays` (30 by default). To keep more, raise that setting in `~/.claude/settings.json`, or export regularly. `token_counter.py --span 1h --since 30d --by model` gives finer spans over the same logs.

## 6. Logging somewhere for review

`evaluator.py export --to DIR [--label NAME] [--git] [--push]` writes:

- `usage_daily.csv`: tokens, weighted tokens, dollars, thinking tokens and web searches per day, model and effort;
- `readings.jsonl`: plan readings, numbers only;
- the history files, merged without duplicates;
- a README.

`--git` commits the export in DIR. `--push` also pushes it, to GitHub or any remote. Project names are left out unless you add `--with-projects`.

To log after every task automatically, run `tbr.py standards --set log_to=<DIR>`. `tbr.py report` then exports there, commits if DIR is a git repository, and pushes if the repository has a remote.

## 7. Platforms

`evaluator.py platforms` prints what can be measured where:

| Platform | Measured | How |
|---|---|---|
| Claude Code (terminal, IDE, desktop app) | everything | local logs, status line or `limits --probe` |
| Claude Code on the web | everything, while the session lasts | export to a repository before the container ends |
| Claude apps: chat on web, desktop and mobile | plan % | read Settings > Usage, then run `evaluator.py reading 37 --window five_hour --platform mobile`. The explain-usage skill, where listed, gives measured token totals inside a conversation |
| API and Agent SDK | each request | the response's `usage` block. An API key has no plan windows |

To use the skill in the Claude apps, upload `dist/token-budget-runner.skill` in Settings > Capabilities > Skills. The scripts run there only where code execution is available, and they see no local logs. What works there:

- `reading` for the Settings > Usage percentage;
- `calibration add` for a figure measured in Claude Code on the same account, then `tbr.py gate --unit points`;
- `tbr.py estimate --usage` with explain-usage snapshots, or `--context-chars` from text length (about 2.2 characters per input token built in; 2.78 from `token_counter.py textrate` is the output reply rate) (corrected 2026-12-11 per updates in repo/Update 1b corrections.md item 10; log: Update 3);
- `tbr.py mode`, with the default kept in project instructions or memory, since files do not last between conversations.

`tests/apps/apps_sim.py` runs all of these from the package in an empty folder with no logs and no `claude` command.

## 8. New models, prices and plans

- **Prices.** `token_counter.py rates` fits each model's price and cache-read weight from Claude Code's own cost figures. It flags any model that is new or whose price differs from the built-in table. `rates --save` stores the fitted prices, which then take precedence over the table.
- **Capacities.** Context window and output limit are recorded from what Claude Code reports, so a new model's limits appear after its first run.
- **Windows.** Any window Claude Code reports is recorded and measured under its own name.
- **Plans.** The plan is a label, so a new plan needs no code change.
- **After a Claude Code update.** Run `selftest.py --live`.
