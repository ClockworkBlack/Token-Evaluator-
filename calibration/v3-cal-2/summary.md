# Benchmark run `v3-cal-2`

18 runs: 3 tasks x 2 models x 2 efforts, 3 to 3 repeats per setting. 11 passed. Total 5,120,353 tokens, list price $1.57 (MEASURED, Claude Code session logs). Claude Code 2.1.347, plan label `unlabelled`, 2026-12-14T23:56 to 2026-12-14T23:58.

Tokens per run are the sum of four kinds, each counted exactly: fresh input, cache writes, cache reads and output (output includes thinking). In 18 of 18 runs that reported a total the session log's total equals Claude Code's own total for the run.

## Median total tokens per run, by task and setting

### haiku

| Level | Task | low | medium |
|---|---|---|---|
| 4 | definition-audit-v4 | 529,229 (3/3) |  |
| 5 | bugfix-library-v4 | 549,012 (0/3) |  |
| 6 | csv-merge-notools-v4 | 46,842 (0/3) |  |

Each cell: median tokens of the runs (passed/runs).

### sonnet

| Level | Task | low | medium |
|---|---|---|---|
| 4 | definition-audit-v4 |  | 280,118 (3/3) |
| 5 | bugfix-library-v4 |  | 226,271 (3/3) |
| 6 | csv-merge-notools-v4 |  | 30,104 (2/3) |

Each cell: median tokens of the runs (passed/runs).

## Passes by task and model (all efforts together)

| Level | Task | haiku | sonnet |
|---|---|---|---|
| 4 | definition-audit-v4 | 3/3 | 3/3 |
| 5 | bugfix-library-v4 | 0/3 | 3/3 |
| 6 | csv-merge-notools-v4 | 0/3 | 2/3 |

## Every setting

| Level | Task | Model | Effort | Runs | Passed | Requests (median) | Tokens: lowest | median | highest | Output tokens (median) | List price (median) | Seconds (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4 | definition-audit-v4 | haiku | low | 3 | 3 | 10 | 413,249 | 529,229 | 589,494 | 9,494 | $0.0162 | 40 |
| 4 | definition-audit-v4 | sonnet | medium | 3 | 3 | 6 | 276,603 | 280,118 | 502,087 | 3,571 | $0.1495 | 24 |
| 5 | bugfix-library-v4 | haiku | low | 3 | 0 | 9 | 368,751 | 549,012 | 705,001 | 16,204 | $0.0221 | 63 |
| 5 | bugfix-library-v4 | sonnet | medium | 3 | 3 | 5 | 225,935 | 226,271 | 226,638 | 2,932 | $0.1267 | 22 |
| 6 | csv-merge-notools-v4 | haiku | low | 3 | 0 | 1 | 32,546 | 46,842 | 52,490 | 31,624 | $0.0161 | 102 |
| 6 | csv-merge-notools-v4 | sonnet | medium | 3 | 2 | 1 | 29,987 | 30,104 | 35,996 | 15,706 | $0.1619 | 82 |

## Totals by model

| Model | Runs | Passed | Total tokens | Fresh input | Cache writes | Cache reads | Output | List price |
|---|---|---|---|---|---|---|---|---|
| haiku | 9 | 3 | 3,286,614 | 120 | 218,113 | 2,908,892 | 159,489 | $0.1525 |
| sonnet | 9 | 8 | 1,833,739 | 82 | 133,407 | 1,627,706 | 72,544 | $1.42 |

## Checks of L4 definition-audit-v4 (passed/runs, all efforts together)

A run passes when every check passes; the checks show how far a run got when it did not. Score is the share of checks passed.

| Check | haiku | sonnet |
|---|---|---|
| answer_found | 3/3 | 3/3 |
| billed_net_usd | 3/3 | 3/3 |
| credit_notes_usd | 3/3 | 3/3 |
| invoices_issued_counted | 3/3 | 3/3 |
| q1_revenue_usd | 3/3 | 3/3 |
| recognized_usd | 3/3 | 3/3 |
| revenue_2026_01 | 3/3 | 3/3 |
| revenue_2026_02 | 3/3 | 3/3 |
| revenue_2026_03 | 3/3 | 3/3 |

Mean score (share of checks passed) by model and effort:

| Model | low | medium |
|---|---|---|
| haiku | 100% |  |
| sonnet |  | 100% |

## Checks of L5 bugfix-library-v4 (passed/runs, all efforts together)

A run passes when every check passes; the checks show how far a run got when it did not. Score is the share of checks passed.

| Check | haiku | sonnet |
|---|---|---|
| age_buckets | 3/3 | 3/3 |
| allocate_largest_remainder | 3/3 | 3/3 |
| business_days | 3/3 | 3/3 |
| due_date_holidays | 3/3 | 3/3 |
| files_intact | 3/3 | 3/3 |
| format_money_negative | 3/3 | 3/3 |
| late_fee_cap | 2/3 | 3/3 |
| late_fee_grace | 3/3 | 3/3 |
| late_fee_rounding | 3/3 | 3/3 |
| month_ends | 3/3 | 3/3 |
| month_keys | 3/3 | 3/3 |
| parse_money_exact | 3/3 | 3/3 |
| prorate_rounding | 3/3 | 3/3 |
| quarter_keys | 1/3 | 3/3 |
| regression | 3/3 | 3/3 |
| summary_no_shared_state | 3/3 | 3/3 |
| summary_order | 3/3 | 3/3 |
| tax_negative_ties | 3/3 | 3/3 |
| terms_parse | 3/3 | 3/3 |
| top_customers_zero | 3/3 | 3/3 |
| visible_tests | 3/3 | 3/3 |

Mean score (share of checks passed) by model and effort:

| Model | low | medium |
|---|---|---|
| haiku | 95% |  |
| sonnet |  | 100% |

## Checks of L6 csv-merge-notools-v4 (passed/runs, all efforts together)

A run passes when every check passes; the checks show how far a run got when it did not. Score is the share of checks passed.

| Check | haiku | sonnet |
|---|---|---|
| answer_found | 3/3 | 3/3 |
| central | 1/3 | 3/3 |
| east | 0/3 | 3/3 |
| harbor | 3/3 | 3/3 |
| north | 2/3 | 3/3 |
| south | 2/3 | 3/3 |
| west | 2/3 | 2/3 |

Mean score (share of checks passed) by model and effort:

| Model | low | medium |
|---|---|---|
| haiku | 62% |  |
| sonnet |  | 95% |
