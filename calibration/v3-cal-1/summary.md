# Benchmark run `v3-cal-1`

30 runs: 5 tasks x 2 models x 2 efforts, 3 to 3 repeats per setting. 27 passed. Total 4,356,860 tokens, list price $1.46 (MEASURED, Claude Code session logs). Claude Code 2.1.346, plan label `unlabelled`, 2026-12-14T20:03 to 2026-12-14T20:05.

Tokens per run are the sum of four kinds, each counted exactly: fresh input, cache writes, cache reads and output (output includes thinking). In 30 of 30 runs that reported a total the session log's total equals Claude Code's own total for the run.

## Median total tokens per run, by task and setting

### haiku

| Level | Task | low | medium |
|---|---|---|---|
| 4 | definition-audit | 276,658 (3/3) |  |
| 4 | definition-audit-notools | 30,841 (1/3) |  |
| 5 | bugfix-library | 640,701 (3/3) |  |
| 5 | bugfix-library-notools | 15,481 (2/3) |  |
| 6 | csv-merge-notools | 15,548 (3/3) |  |

Each cell: median tokens of the runs (passed/runs).

### sonnet

| Level | Task | low | medium |
|---|---|---|---|
| 4 | definition-audit |  | 280,598 (3/3) |
| 4 | definition-audit-notools |  | 18,661 (3/3) |
| 5 | bugfix-library |  | 174,674 (3/3) |
| 5 | bugfix-library-notools |  | 10,797 (3/3) |
| 6 | csv-merge-notools |  | 10,616 (3/3) |

Each cell: median tokens of the runs (passed/runs).

## Passes by task and model (all efforts together)

| Level | Task | haiku | sonnet |
|---|---|---|---|
| 4 | definition-audit | 3/3 | 3/3 |
| 4 | definition-audit-notools | 1/3 | 3/3 |
| 5 | bugfix-library | 3/3 | 3/3 |
| 5 | bugfix-library-notools | 2/3 | 3/3 |
| 6 | csv-merge-notools | 3/3 | 3/3 |

## Every setting

| Level | Task | Model | Effort | Runs | Passed | Requests (median) | Tokens: lowest | median | highest | Output tokens (median) | List price (median) | Seconds (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4 | definition-audit | haiku | low | 3 | 3 | 5 | 276,077 | 276,658 | 276,795 | 6,537 | $0.0123 | 27 |
| 4 | definition-audit-notools | haiku | low | 3 | 1 | 1 | 29,301 | 30,841 | 36,028 | 19,522 | $0.0108 | 71 |
| 4 | definition-audit | sonnet | medium | 3 | 3 | 6 | 279,538 | 280,598 | 323,418 | 4,012 | $0.1492 | 24 |
| 4 | definition-audit-notools | sonnet | medium | 3 | 3 | 1 | 18,395 | 18,661 | 19,157 | 8,163 | $0.0861 | 50 |
| 5 | bugfix-library-notools | haiku | low | 3 | 2 | 1 | 14,969 | 15,481 | 17,355 | 6,592 | $0.0044 | 27 |
| 5 | bugfix-library | haiku | low | 3 | 3 | 12 | 285,726 | 640,701 | 880,753 | 13,220 | $0.0186 | 53 |
| 5 | bugfix-library | sonnet | medium | 3 | 3 | 4 | 174,609 | 174,674 | 174,895 | 1,781 | $0.0946 | 16 |
| 5 | bugfix-library-notools | sonnet | medium | 3 | 3 | 1 | 10,757 | 10,797 | 10,873 | 2,729 | $0.0323 | 16 |
| 6 | csv-merge-notools | haiku | low | 3 | 3 | 1 | 13,560 | 15,548 | 17,684 | 8,278 | $0.0044 | 26 |
| 6 | csv-merge-notools | sonnet | medium | 3 | 3 | 1 | 10,615 | 10,616 | 11,780 | 4,167 | $0.0457 | 22 |

## Totals by model

| Model | Runs | Passed | Total tokens | Fresh input | Cache writes | Cache reads | Output | List price |
|---|---|---|---|---|---|---|---|---|
| haiku | 15 | 12 | 2,827,477 | 116 | 214,490 | 2,452,655 | 160,216 | $0.1475 |
| sonnet | 15 | 15 | 1,529,383 | 80 | 135,652 | 1,329,491 | 64,160 | $1.32 |

## Checks of L4 definition-audit (passed/runs, all efforts together)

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

## Checks of L4 definition-audit-notools (passed/runs, all efforts together)

A run passes when every check passes; the checks show how far a run got when it did not. Score is the share of checks passed.

| Check | haiku | sonnet |
|---|---|---|
| answer_found | 3/3 | 3/3 |
| billed_net_usd | 3/3 | 3/3 |
| credit_notes_usd | 2/3 | 3/3 |
| invoices_issued_counted | 3/3 | 3/3 |
| q1_revenue_usd | 1/3 | 3/3 |
| recognized_usd | 2/3 | 3/3 |
| revenue_2026_01 | 1/3 | 3/3 |
| revenue_2026_02 | 2/3 | 3/3 |
| revenue_2026_03 | 2/3 | 3/3 |

Mean score (share of checks passed) by model and effort:

| Model | low | medium |
|---|---|---|
| haiku | 70% |  |
| sonnet |  | 100% |

## Checks of L5 bugfix-library (passed/runs, all efforts together)

A run passes when every check passes; the checks show how far a run got when it did not. Score is the share of checks passed.

| Check | haiku | sonnet |
|---|---|---|
| allocate_largest_remainder | 3/3 | 3/3 |
| business_days | 3/3 | 3/3 |
| due_date_holidays | 3/3 | 3/3 |
| files_intact | 3/3 | 3/3 |
| format_money_negative | 3/3 | 3/3 |
| late_fee_cap | 3/3 | 3/3 |
| late_fee_grace | 3/3 | 3/3 |
| late_fee_rounding | 3/3 | 3/3 |
| month_keys | 3/3 | 3/3 |
| parse_money_exact | 3/3 | 3/3 |
| regression | 3/3 | 3/3 |
| summary_no_shared_state | 3/3 | 3/3 |
| summary_order | 3/3 | 3/3 |
| visible_tests | 3/3 | 3/3 |

Mean score (share of checks passed) by model and effort:

| Model | low | medium |
|---|---|---|
| haiku | 100% |  |
| sonnet |  | 100% |

## Checks of L5 bugfix-library-notools (passed/runs, all efforts together)

A run passes when every check passes; the checks show how far a run got when it did not. Score is the share of checks passed.

| Check | haiku | sonnet |
|---|---|---|
| allocate_largest_remainder | 3/3 | 3/3 |
| business_days | 3/3 | 3/3 |
| due_date_holidays | 3/3 | 3/3 |
| files_intact | 3/3 | 3/3 |
| format_money_negative | 3/3 | 3/3 |
| late_fee_cap | 2/3 | 3/3 |
| late_fee_grace | 3/3 | 3/3 |
| late_fee_rounding | 3/3 | 3/3 |
| month_keys | 3/3 | 3/3 |
| parse_money_exact | 3/3 | 3/3 |
| regression | 3/3 | 3/3 |
| summary_no_shared_state | 3/3 | 3/3 |
| summary_order | 3/3 | 3/3 |
| visible_tests | 3/3 | 3/3 |

Mean score (share of checks passed) by model and effort:

| Model | low | medium |
|---|---|---|
| haiku | 98% |  |
| sonnet |  | 100% |

## Checks of L6 csv-merge-notools (passed/runs, all efforts together)

A run passes when every check passes; the checks show how far a run got when it did not. Score is the share of checks passed.

| Check | haiku | sonnet |
|---|---|---|
| answer_found | 3/3 | 3/3 |
| north | 3/3 | 3/3 |
| south | 3/3 | 3/3 |
| west | 3/3 | 3/3 |

Mean score (share of checks passed) by model and effort:

| Model | low | medium |
|---|---|---|
| haiku | 100% |  |
| sonnet |  | 100% |
