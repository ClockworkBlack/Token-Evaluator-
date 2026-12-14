# Benchmark run `baseline-10x-2026-12`

600 runs: 10 tasks x 4 models x 5 efforts, 3 to 3 repeats per setting. 534 passed. Total 766,787,630 tokens, list price $610.57 (MEASURED, Claude Code session logs). Claude Code 2.1.341, plan label `unlabelled`, 2026-12-10T22:01 to 2026-12-11T05:37.

Tokens per run are the sum of four kinds, each counted exactly: fresh input, cache writes, cache reads and output (output includes thinking). In 569 of 569 runs that reported a total the session log's total equals Claude Code's own total for the run (the other 31 runs reported no total, for example a timed-out run stopped before Claude Code printed one; their tokens come from the log alone).

## Median total tokens per run, by task and setting

### haiku

| Level | Task | low | medium | high | xhigh | max |
|---|---|---|---|---|---|---|
| 1 | sum | 3,519 (3/3) | 3,520 (3/3) | 3,519 (3/3) | 3,522 (3/3) | 3,519 (3/3) |
| 2 | sort-words | 3,598 (3/3) | 3,599 (3/3) | 3,598 (3/3) | 3,602 (2/3) | 3,995 (3/3) |
| 3 | explain | 4,174 (3/3) | 4,212 (3/3) | 5,140 (3/3) | 5,779 (3/3) | 21,753 (3/3) |
| 4 | definition | 147,198 (0/3) | 171,229 (0/3) | 145,734 (1/3) | 144,546 (3/3) | 189,820 (3/3) |
| 5 | bugfix | 105,534 (3/3) | 130,510 (3/3) | 133,459 (3/3) | 347,962 (3/3) | 772,629 (3/3) |
| 6 | csv-merge | 202,434 (3/3) | 181,112 (3/3) | 249,842 (3/3) | 440,663 (3/3) | 673,826 (3/3) |
| 7 | ledger | 47,223 (3/3) | 61,475 (2/3) | 69,907 (3/3) | 89,264 (3/3) | 556,376 (1/3) |
| 8 | longest-regex | 501,363 (3/3) | 1,191,872 (3/3) | 1,298,460 (3/3) | 2,920,146 (3/3) | 3,448,466 (3/3) |
| 9 | inventory | 73,025 (0/3) | 72,281 (0/3) | 99,641 (0/3) | 558,892 (0/3) | 558,880 (0/3) |
| 10 | sql-engine | 8,867,979 (3/3) | 4,497,098 (3/3) | 11,193,252 (3/3) | 20,508,105 (3/3) | 29,793,218 (2/3) |

Each cell: median tokens of the runs (passed/runs).

### sonnet

| Level | Task | low | medium | high | xhigh | max |
|---|---|---|---|---|---|---|
| 1 | sum | 2,697 (3/3) | 2,698 (3/3) | 2,697 (3/3) | 2,700 (3/3) | 2,697 (3/3) |
| 2 | sort-words | 2,776 (3/3) | 2,777 (3/3) | 2,776 (3/3) | 2,779 (3/3) | 2,879 (3/3) |
| 3 | explain | 3,449 (3/3) | 3,380 (3/3) | 3,514 (3/3) | 3,497 (3/3) | 9,984 (3/3) |
| 4 | definition | 190,395 (2/3) | 134,680 (3/3) | 158,664 (3/3) | 106,064 (3/3) | 246,379 (3/3) |
| 5 | bugfix | 73,839 (3/3) | 74,100 (3/3) | 74,632 (3/3) | 101,977 (3/3) | 432,439 (3/3) |
| 6 | csv-merge | 163,096 (3/3) | 134,789 (3/3) | 107,875 (3/3) | 304,299 (3/3) | 529,111 (3/3) |
| 7 | ledger | 20,361 (1/3) | 20,907 (3/3) | 28,336 (3/3) | 37,279 (3/3) | 97,964 (3/3) |
| 8 | longest-regex | 238,464 (3/3) | 334,835 (3/3) | 504,880 (3/3) | 1,593,218 (3/3) | 14,472,082 (1/3) |
| 9 | inventory | 54,087 (3/3) | 56,971 (2/3) | 79,308 (3/3) | 104,657 (3/3) | 555,592 (0/3) |
| 10 | sql-engine | 826,175 (3/3) | 1,211,127 (3/3) | 4,190,329 (3/3) | 24,656,970 (1/3) | 16,066,979 (0/3) |

Each cell: median tokens of the runs (passed/runs).

### opus

| Level | Task | low | medium | high | xhigh | max |
|---|---|---|---|---|---|---|
| 1 | sum | 2,765 (3/3) | 2,766 (3/3) | 2,765 (3/3) | 2,768 (3/3) | 2,810 (3/3) |
| 2 | sort-words | 2,844 (3/3) | 2,845 (3/3) | 2,844 (3/3) | 2,847 (3/3) | 2,972 (3/3) |
| 3 | explain | 3,545 (3/3) | 3,566 (3/3) | 3,561 (3/3) | 3,587 (3/3) | 35,696 (3/3) |
| 4 | definition | 130,769 (3/3) | 131,142 (3/3) | 105,616 (3/3) | 106,097 (3/3) | 174,372 (3/3) |
| 5 | bugfix | 74,108 (3/3) | 74,238 (3/3) | 74,317 (3/3) | 75,286 (3/3) | 350,755 (3/3) |
| 6 | csv-merge | 134,128 (3/3) | 204,842 (3/3) | 273,306 (3/3) | 270,482 (3/3) | 344,221 (3/3) |
| 7 | ledger | 20,143 (3/3) | 21,115 (3/3) | 24,612 (3/3) | 33,891 (3/3) | 81,218 (3/3) |
| 8 | longest-regex | 232,259 (3/3) | 495,531 (3/3) | 826,481 (3/3) | 2,473,053 (2/3) | 7,434,422 (0/3) |
| 9 | inventory | 41,081 (2/3) | 54,324 (3/3) | 53,563 (3/3) | 84,026 (3/3) | 277,776 (1/3) |
| 10 | sql-engine | 1,150,906 (2/3) | 4,649,427 (3/3) | 8,947,581 (3/3) | 15,024,229 (0/3) | 2,174,731 (0/3) |

Each cell: median tokens of the runs (passed/runs).

### fable

| Level | Task | low | medium | high | xhigh | max |
|---|---|---|---|---|---|---|
| 1 | sum | 4,123 (3/3) | 4,124 (3/3) | 4,123 (3/3) | 4,126 (3/3) | 4,174 (3/3) |
| 2 | sort-words | 4,202 (3/3) | 4,203 (3/3) | 4,202 (3/3) | 4,205 (3/3) | 4,290 (3/3) |
| 3 | explain | 4,877 (3/3) | 4,862 (3/3) | 4,872 (3/3) | 4,915 (3/3) | 12,860 (3/3) |
| 4 | definition | 167,718 (3/3) | 83,353 (3/3) | 112,723 (3/3) | 116,430 (3/3) | 219,240 (3/3) |
| 5 | bugfix | 105,633 (3/3) | 105,841 (3/3) | 107,429 (3/3) | 79,924 (3/3) | 720,158 (3/3) |
| 6 | csv-merge | 88,644 (3/3) | 89,310 (3/3) | 120,816 (3/3) | 229,414 (3/3) | 357,621 (3/3) |
| 7 | ledger | 21,623 (3/3) | 21,365 (3/3) | 32,467 (3/3) | 51,116 (3/3) | 81,965 (3/3) |
| 8 | longest-regex | 453,857 (3/3) | 250,475 (3/3) | 1,464,503 (3/3) | 3,826,452 (3/3) | 5,088,732 (2/3) |
| 9 | inventory | 50,163 (3/3) | 53,651 (3/3) | 71,863 (3/3) | 120,199 (3/3) | 280,492 (0/3) |
| 10 | sql-engine | 1,736,815 (3/3) | 1,908,028 (3/3) | 7,655,873 (3/3) | 8,715,718 (0/3) | 648,150 (0/3) |

Each cell: median tokens of the runs (passed/runs).

## Passes by task and model (all efforts together)

| Level | Task | haiku | sonnet | opus | fable |
|---|---|---|---|---|---|
| 1 | sum | 15/15 | 15/15 | 15/15 | 15/15 |
| 2 | sort-words | 14/15 | 15/15 | 15/15 | 15/15 |
| 3 | explain | 15/15 | 15/15 | 15/15 | 15/15 |
| 4 | definition | 7/15 | 14/15 | 15/15 | 15/15 |
| 5 | bugfix | 15/15 | 15/15 | 15/15 | 15/15 |
| 6 | csv-merge | 15/15 | 15/15 | 15/15 | 15/15 |
| 7 | ledger | 12/15 | 13/15 | 15/15 | 15/15 |
| 8 | longest-regex | 15/15 | 13/15 | 11/15 | 14/15 |
| 9 | inventory | 0/15 | 11/15 | 12/15 | 12/15 |
| 10 | sql-engine | 14/15 | 10/15 | 8/15 | 9/15 |

## Every setting

| Level | Task | Model | Effort | Runs | Passed | Requests (median) | Tokens: lowest | median | highest | Output tokens (median) | List price (median) | Seconds (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | sum | haiku | low | 3 | 3 | 1 | 3,519 | 3,519 | 3,520 | 4 | $0.0003 | 2 |
| 1 | sum | haiku | medium | 3 | 3 | 1 | 3,520 | 3,520 | 3,521 | 4 | $0.0002 | 2 |
| 1 | sum | haiku | high | 3 | 3 | 1 | 3,519 | 3,519 | 3,520 | 4 | $0.0002 | 2 |
| 1 | sum | haiku | xhigh | 3 | 3 | 1 | 3,522 | 3,522 | 3,523 | 4 | $0.0002 | 2 |
| 1 | sum | haiku | max | 3 | 3 | 1 | 3,519 | 3,519 | 3,530 | 4 | $0.0002 | 2 |
| 1 | sum | sonnet | low | 3 | 3 | 1 | 2,697 | 2,697 | 2,697 | 4 | $0.0047 | 2 |
| 1 | sum | sonnet | medium | 3 | 3 | 1 | 2,698 | 2,698 | 2,698 | 4 | $0.0028 | 2 |
| 1 | sum | sonnet | high | 3 | 3 | 1 | 2,697 | 2,697 | 2,697 | 4 | $0.0028 | 2 |
| 1 | sum | sonnet | xhigh | 3 | 3 | 1 | 2,700 | 2,700 | 2,700 | 4 | $0.0028 | 2 |
| 1 | sum | sonnet | max | 3 | 3 | 1 | 2,697 | 2,697 | 2,697 | 4 | $0.0028 | 2 |
| 1 | sum | opus | low | 3 | 3 | 1 | 2,765 | 2,765 | 2,765 | 4 | $0.0094 | 1 |
| 1 | sum | opus | medium | 3 | 3 | 1 | 2,766 | 2,766 | 2,766 | 4 | $0.0056 | 2 |
| 1 | sum | opus | high | 3 | 3 | 1 | 2,765 | 2,765 | 2,765 | 4 | $0.0056 | 1 |
| 1 | sum | opus | xhigh | 3 | 3 | 1 | 2,768 | 2,768 | 2,781 | 4 | $0.0056 | 2 |
| 1 | sum | opus | max | 3 | 3 | 1 | 2,810 | 2,810 | 2,813 | 49 | $0.0065 | 2 |
| 1 | sum | fable | low | 3 | 3 | 1 | 4,123 | 4,123 | 4,123 | 4 | $0.0187 | 1 |
| 1 | sum | fable | medium | 3 | 3 | 1 | 4,124 | 4,124 | 4,124 | 4 | $0.0110 | 1 |
| 1 | sum | fable | high | 3 | 3 | 1 | 4,123 | 4,123 | 4,123 | 4 | $0.0110 | 2 |
| 1 | sum | fable | xhigh | 3 | 3 | 1 | 4,126 | 4,126 | 4,126 | 4 | $0.0110 | 2 |
| 1 | sum | fable | max | 3 | 3 | 1 | 4,170 | 4,174 | 4,174 | 55 | $0.0130 | 2 |
| 2 | sort-words | haiku | low | 3 | 3 | 1 | 3,598 | 3,598 | 3,599 | 38 | $0.0003 | 2 |
| 2 | sort-words | haiku | medium | 3 | 3 | 1 | 3,599 | 3,599 | 3,600 | 38 | $0.0002 | 2 |
| 2 | sort-words | haiku | high | 3 | 3 | 1 | 3,598 | 3,598 | 3,599 | 38 | $0.0002 | 2 |
| 2 | sort-words | haiku | xhigh | 3 | 2 | 1 | 3,601 | 3,602 | 3,607 | 38 | $0.0002 | 2 |
| 2 | sort-words | haiku | max | 3 | 3 | 1 | 3,598 | 3,995 | 4,060 | 435 | $0.0004 | 3 |
| 2 | sort-words | sonnet | low | 3 | 3 | 1 | 2,776 | 2,776 | 2,776 | 38 | $0.0052 | 2 |
| 2 | sort-words | sonnet | medium | 3 | 3 | 1 | 2,777 | 2,777 | 2,777 | 38 | $0.0032 | 2 |
| 2 | sort-words | sonnet | high | 3 | 3 | 1 | 2,776 | 2,776 | 2,776 | 38 | $0.0032 | 2 |
| 2 | sort-words | sonnet | xhigh | 3 | 3 | 1 | 2,779 | 2,779 | 2,779 | 38 | $0.0032 | 2 |
| 2 | sort-words | sonnet | max | 3 | 3 | 1 | 2,776 | 2,879 | 2,918 | 141 | $0.0042 | 2 |
| 2 | sort-words | opus | low | 3 | 3 | 1 | 2,844 | 2,844 | 2,844 | 38 | $0.0104 | 1 |
| 2 | sort-words | opus | medium | 3 | 3 | 1 | 2,845 | 2,845 | 2,845 | 38 | $0.0063 | 2 |
| 2 | sort-words | opus | high | 3 | 3 | 1 | 2,844 | 2,844 | 2,844 | 38 | $0.0063 | 1 |
| 2 | sort-words | opus | xhigh | 3 | 3 | 1 | 2,847 | 2,847 | 2,847 | 38 | $0.0063 | 2 |
| 2 | sort-words | opus | max | 3 | 3 | 1 | 2,892 | 2,972 | 2,987 | 166 | $0.0088 | 3 |
| 2 | sort-words | fable | low | 3 | 3 | 1 | 4,202 | 4,202 | 4,202 | 38 | $0.0208 | 2 |
| 2 | sort-words | fable | medium | 3 | 3 | 1 | 4,203 | 4,203 | 4,203 | 38 | $0.0124 | 1 |
| 2 | sort-words | fable | high | 3 | 3 | 1 | 4,202 | 4,202 | 4,202 | 38 | $0.0124 | 2 |
| 2 | sort-words | fable | xhigh | 3 | 3 | 1 | 4,205 | 4,205 | 4,205 | 38 | $0.0124 | 2 |
| 2 | sort-words | fable | max | 3 | 3 | 1 | 4,290 | 4,290 | 4,343 | 126 | $0.0159 | 3 |
| 3 | explain | haiku | low | 3 | 3 | 1 | 4,174 | 4,174 | 4,275 | 646 | $0.0006 | 5 |
| 3 | explain | haiku | medium | 3 | 3 | 1 | 4,192 | 4,212 | 4,258 | 683 | $0.0005 | 5 |
| 3 | explain | haiku | high | 3 | 3 | 1 | 4,166 | 5,140 | 5,427 | 1,611 | $0.0010 | 8 |
| 3 | explain | haiku | xhigh | 3 | 3 | 1 | 5,446 | 5,779 | 8,307 | 2,248 | $0.0013 | 12 |
| 3 | explain | haiku | max | 3 | 3 | 1 | 21,325 | 21,753 | 23,364 | 18,224 | $0.0093 | 65 |
| 3 | explain | sonnet | low | 3 | 3 | 1 | 3,428 | 3,449 | 3,474 | 743 | $0.0122 | 7 |
| 3 | explain | sonnet | medium | 3 | 3 | 1 | 3,369 | 3,380 | 3,440 | 673 | $0.0095 | 7 |
| 3 | explain | sonnet | high | 3 | 3 | 1 | 3,514 | 3,514 | 3,516 | 808 | $0.0108 | 8 |
| 3 | explain | sonnet | xhigh | 3 | 3 | 1 | 3,487 | 3,497 | 5,071 | 788 | $0.0107 | 8 |
| 3 | explain | sonnet | max | 3 | 3 | 1 | 5,685 | 9,984 | 10,427 | 7,278 | $0.0755 | 40 |
| 3 | explain | opus | low | 3 | 3 | 1 | 3,539 | 3,545 | 3,622 | 771 | $0.0248 | 9 |
| 3 | explain | opus | medium | 3 | 3 | 1 | 3,550 | 3,566 | 3,584 | 791 | $0.0213 | 9 |
| 3 | explain | opus | high | 3 | 3 | 1 | 3,534 | 3,561 | 3,598 | 787 | $0.0212 | 9 |
| 3 | explain | opus | xhigh | 3 | 3 | 1 | 3,583 | 3,587 | 5,516 | 810 | $0.0217 | 9 |
| 3 | explain | opus | max | 3 | 3 | 1 | 19,061 | 35,696 | 42,936 | 32,922 | $0.6639 | 249 |
| 3 | explain | fable | low | 3 | 3 | 1 | 4,867 | 4,877 | 4,890 | 745 | $0.0485 | 8 |
| 3 | explain | fable | medium | 3 | 3 | 1 | 4,860 | 4,862 | 4,892 | 729 | $0.0400 | 9 |
| 3 | explain | fable | high | 3 | 3 | 1 | 4,869 | 4,872 | 4,931 | 740 | $0.0404 | 9 |
| 3 | explain | fable | xhigh | 3 | 3 | 1 | 4,903 | 4,915 | 4,930 | 780 | $0.0421 | 10 |
| 3 | explain | fable | max | 3 | 3 | 1 | 12,339 | 12,860 | 14,043 | 8,728 | $0.3600 | 73 |
| 4 | definition | haiku | low | 3 | 0 | 5 | 143,884 | 147,198 | 199,831 | 3,608 | $0.0060 | 16 |
| 4 | definition | haiku | medium | 3 | 0 | 6 | 140,829 | 171,229 | 249,605 | 1,725 | $0.0050 | 11 |
| 4 | definition | haiku | high | 3 | 1 | 5 | 140,615 | 145,734 | 172,831 | 1,322 | $0.0047 | 10 |
| 4 | definition | haiku | xhigh | 3 | 3 | 5 | 141,529 | 144,546 | 207,135 | 1,297 | $0.0045 | 9 |
| 4 | definition | haiku | max | 3 | 3 | 5 | 107,359 | 189,820 | 207,330 | 22,278 | $0.0143 | 84 |
| 4 | definition | sonnet | low | 3 | 2 | 7 | 160,982 | 190,395 | 191,650 | 1,307 | $0.0829 | 12 |
| 4 | definition | sonnet | medium | 3 | 3 | 5 | 134,030 | 134,680 | 158,665 | 1,592 | $0.0745 | 13 |
| 4 | definition | sonnet | high | 3 | 3 | 6 | 158,216 | 158,664 | 190,169 | 904 | $0.0633 | 9 |
| 4 | definition | sonnet | xhigh | 3 | 3 | 4 | 105,740 | 106,064 | 137,787 | 753 | $0.0566 | 7 |
| 4 | definition | sonnet | max | 3 | 3 | 8 | 241,842 | 246,379 | 289,496 | 4,766 | $0.1366 | 31 |
| 4 | definition | opus | low | 3 | 3 | 5 | 130,630 | 130,769 | 188,983 | 423 | $0.1200 | 6 |
| 4 | definition | opus | medium | 3 | 3 | 5 | 105,183 | 131,142 | 132,816 | 622 | $0.1115 | 7 |
| 4 | definition | opus | high | 3 | 3 | 4 | 105,603 | 105,616 | 106,218 | 576 | $0.1073 | 6 |
| 4 | definition | opus | xhigh | 3 | 3 | 4 | 106,013 | 106,097 | 133,420 | 648 | $0.1103 | 7 |
| 4 | definition | opus | max | 3 | 3 | 6 | 173,781 | 174,372 | 174,488 | 2,355 | $0.1894 | 22 |
| 4 | definition | fable | low | 3 | 3 | 6 | 140,734 | 167,718 | 176,177 | 1,090 | $0.2504 | 11 |
| 4 | definition | fable | medium | 3 | 3 | 3 | 83,154 | 83,353 | 176,502 | 483 | $0.1887 | 8 |
| 4 | definition | fable | high | 3 | 3 | 4 | 83,830 | 112,723 | 180,547 | 1,029 | $0.2285 | 10 |
| 4 | definition | fable | xhigh | 3 | 3 | 4 | 116,106 | 116,430 | 180,948 | 811 | $0.2474 | 9 |
| 4 | definition | fable | max | 3 | 3 | 7 | 150,369 | 219,240 | 220,422 | 3,551 | $0.4289 | 32 |
| 5 | bugfix | haiku | low | 3 | 3 | 4 | 103,753 | 105,534 | 132,631 | 1,569 | $0.0043 | 10 |
| 5 | bugfix | haiku | medium | 3 | 3 | 5 | 104,621 | 130,510 | 133,546 | 1,815 | $0.0041 | 11 |
| 5 | bugfix | haiku | high | 3 | 3 | 5 | 105,734 | 133,459 | 135,458 | 2,554 | $0.0045 | 14 |
| 5 | bugfix | haiku | xhigh | 3 | 3 | 11 | 331,615 | 347,962 | 406,868 | 10,022 | $0.0119 | 50 |
| 5 | bugfix | haiku | max | 3 | 3 | 11 | 575,453 | 772,629 | 1,095,929 | 53,679 | $0.0491 | 234 |
| 5 | bugfix | sonnet | low | 3 | 3 | 3 | 73,828 | 73,839 | 74,403 | 636 | $0.0561 | 7 |
| 5 | bugfix | sonnet | medium | 3 | 3 | 3 | 74,066 | 74,100 | 99,922 | 751 | $0.0511 | 8 |
| 5 | bugfix | sonnet | high | 3 | 3 | 3 | 74,607 | 74,632 | 74,739 | 972 | $0.0544 | 9 |
| 5 | bugfix | sonnet | xhigh | 3 | 3 | 4 | 101,670 | 101,977 | 181,938 | 1,782 | $0.0691 | 14 |
| 5 | bugfix | sonnet | max | 3 | 3 | 11 | 418,136 | 432,439 | 527,139 | 25,024 | $0.4274 | 182 |
| 5 | bugfix | opus | low | 3 | 3 | 3 | 74,040 | 74,108 | 99,474 | 714 | $0.1149 | 7 |
| 5 | bugfix | opus | medium | 3 | 3 | 3 | 74,156 | 74,238 | 74,638 | 825 | $0.1037 | 8 |
| 5 | bugfix | opus | high | 3 | 3 | 3 | 74,247 | 74,317 | 74,439 | 840 | $0.1045 | 8 |
| 5 | bugfix | opus | xhigh | 3 | 3 | 3 | 75,228 | 75,286 | 75,315 | 1,220 | $0.1156 | 11 |
| 5 | bugfix | opus | max | 3 | 3 | 8 | 143,470 | 350,755 | 368,127 | 23,628 | $0.7917 | 216 |
| 5 | bugfix | fable | low | 3 | 3 | 4 | 105,451 | 105,633 | 105,790 | 1,282 | $0.2779 | 12 |
| 5 | bugfix | fable | medium | 3 | 3 | 4 | 105,682 | 105,841 | 106,456 | 1,206 | $0.2271 | 12 |
| 5 | bugfix | fable | high | 3 | 3 | 4 | 106,827 | 107,429 | 107,511 | 1,774 | $0.2578 | 18 |
| 5 | bugfix | fable | xhigh | 3 | 3 | 3 | 79,878 | 79,924 | 80,983 | 1,467 | $0.2341 | 15 |
| 5 | bugfix | fable | max | 3 | 3 | 10 | 508,813 | 720,158 | 744,711 | 56,116 | $3.39 | 560 |
| 6 | csv-merge | haiku | low | 3 | 3 | 7 | 173,180 | 202,434 | 203,244 | 2,500 | $0.0057 | 14 |
| 6 | csv-merge | haiku | medium | 3 | 3 | 6 | 179,908 | 181,112 | 213,775 | 2,808 | $0.0059 | 14 |
| 6 | csv-merge | haiku | high | 3 | 3 | 8 | 215,947 | 249,842 | 393,125 | 3,648 | $0.0074 | 20 |
| 6 | csv-merge | haiku | xhigh | 3 | 3 | 13 | 435,862 | 440,663 | 515,009 | 6,922 | $0.0118 | 38 |
| 6 | csv-merge | haiku | max | 3 | 3 | 16 | 571,133 | 673,826 | 839,714 | 19,786 | $0.0228 | 92 |
| 6 | csv-merge | sonnet | low | 3 | 3 | 6 | 134,042 | 163,096 | 191,966 | 2,290 | $0.0854 | 18 |
| 6 | csv-merge | sonnet | medium | 3 | 3 | 5 | 106,788 | 134,789 | 221,591 | 1,800 | $0.0725 | 13 |
| 6 | csv-merge | sonnet | high | 3 | 3 | 4 | 106,168 | 107,875 | 164,775 | 1,652 | $0.0682 | 12 |
| 6 | csv-merge | sonnet | xhigh | 3 | 3 | 10 | 271,881 | 304,299 | 369,793 | 3,824 | $0.1346 | 27 |
| 6 | csv-merge | sonnet | max | 3 | 3 | 11 | 468,814 | 529,111 | 740,791 | 36,072 | $0.6006 | 251 |
| 6 | csv-merge | opus | low | 3 | 3 | 5 | 79,299 | 134,128 | 164,522 | 1,286 | $0.1361 | 12 |
| 6 | csv-merge | opus | medium | 3 | 3 | 7 | 175,050 | 204,842 | 271,838 | 2,332 | $0.1914 | 20 |
| 6 | csv-merge | opus | high | 3 | 3 | 9 | 112,621 | 273,306 | 299,037 | 2,668 | $0.2248 | 24 |
| 6 | csv-merge | opus | xhigh | 3 | 3 | 9 | 113,098 | 270,482 | 349,086 | 2,963 | $0.2331 | 26 |
| 6 | csv-merge | opus | max | 3 | 3 | 10 | 313,864 | 344,221 | 677,957 | 19,825 | $0.7053 | 178 |
| 6 | csv-merge | fable | low | 3 | 3 | 3 | 85,318 | 88,644 | 115,930 | 797 | $0.2521 | 9 |
| 6 | csv-merge | fable | medium | 3 | 3 | 3 | 89,290 | 89,310 | 89,383 | 1,093 | $0.2591 | 12 |
| 6 | csv-merge | fable | high | 3 | 3 | 4 | 119,140 | 120,816 | 189,446 | 1,941 | $0.3294 | 21 |
| 6 | csv-merge | fable | xhigh | 3 | 3 | 7 | 156,780 | 229,414 | 253,479 | 3,827 | $0.4642 | 38 |
| 6 | csv-merge | fable | max | 3 | 3 | 9 | 262,295 | 357,621 | 369,095 | 17,135 | $1.26 | 164 |
| 7 | ledger | haiku | low | 3 | 3 | 1 | 44,544 | 47,223 | 51,857 | 36,246 | $0.0199 | 125 |
| 7 | ledger | haiku | medium | 3 | 2 | 1 | 60,274 | 61,475 | 70,544 | 50,497 | $0.0255 | 167 |
| 7 | ledger | haiku | high | 3 | 3 | 1 | 59,406 | 69,907 | 82,427 | 58,930 | $0.0297 | 198 |
| 7 | ledger | haiku | xhigh | 3 | 3 | 1 | 88,761 | 89,264 | 96,292 | 78,283 | $0.0394 | 254 |
| 7 | ledger | haiku | max | 3 | 1 | 4 | 272,435 | 556,376 | 556,376 | 512,000 | $0.2616 | 1,569 |
| 7 | ledger | sonnet | low | 3 | 1 | 1 | 18,903 | 20,361 | 20,925 | 10,206 | $0.1220 | 60 |
| 7 | ledger | sonnet | medium | 3 | 3 | 1 | 20,888 | 20,907 | 21,325 | 10,751 | $0.1110 | 61 |
| 7 | ledger | sonnet | high | 3 | 3 | 1 | 22,614 | 28,336 | 30,635 | 18,181 | $0.1853 | 97 |
| 7 | ledger | sonnet | xhigh | 3 | 3 | 1 | 33,633 | 37,279 | 38,507 | 27,121 | $0.2747 | 133 |
| 7 | ledger | sonnet | max | 3 | 3 | 1 | 90,471 | 97,964 | 104,072 | 87,809 | $0.8816 | 408 |
| 7 | ledger | opus | low | 3 | 3 | 1 | 19,590 | 20,143 | 20,476 | 9,920 | $0.2674 | 69 |
| 7 | ledger | opus | medium | 3 | 3 | 1 | 21,024 | 21,115 | 21,230 | 10,891 | $0.2248 | 74 |
| 7 | ledger | opus | high | 3 | 3 | 1 | 23,342 | 24,612 | 27,888 | 14,389 | $0.2948 | 98 |
| 7 | ledger | opus | xhigh | 3 | 3 | 1 | 32,279 | 33,891 | 38,691 | 23,665 | $0.4803 | 158 |
| 7 | ledger | opus | max | 3 | 3 | 1 | 81,206 | 81,218 | 84,599 | 70,995 | $1.43 | 466 |
| 7 | ledger | fable | low | 3 | 3 | 1 | 20,269 | 21,623 | 21,689 | 10,042 | $0.5396 | 76 |
| 7 | ledger | fable | medium | 3 | 3 | 1 | 21,308 | 21,365 | 21,729 | 9,783 | $0.4037 | 74 |
| 7 | ledger | fable | high | 3 | 3 | 1 | 30,215 | 32,467 | 33,337 | 20,886 | $0.8478 | 153 |
| 7 | ledger | fable | xhigh | 3 | 3 | 1 | 49,459 | 51,116 | 56,693 | 39,532 | $1.59 | 289 |
| 7 | ledger | fable | max | 3 | 3 | 1 | 80,921 | 81,965 | 83,631 | 70,383 | $2.83 | 506 |
| 8 | longest-regex | haiku | low | 3 | 3 | 9 | 338,881 | 501,363 | 740,383 | 25,647 | $0.0273 | 116 |
| 8 | longest-regex | haiku | medium | 3 | 3 | 19 | 1,061,929 | 1,191,872 | 1,316,315 | 47,837 | $0.0455 | 211 |
| 8 | longest-regex | haiku | high | 3 | 3 | 18 | 1,018,519 | 1,298,460 | 1,351,583 | 59,104 | $0.0563 | 280 |
| 8 | longest-regex | haiku | xhigh | 3 | 3 | 25 | 1,856,616 | 2,920,146 | 3,639,557 | 110,531 | $0.1077 | 490 |
| 8 | longest-regex | haiku | max | 3 | 3 | 25 | 2,704,984 | 3,448,466 | 6,375,411 | 172,926 | $0.1590 | 775 |
| 8 | longest-regex | sonnet | low | 3 | 3 | 7 | 132,863 | 238,464 | 283,004 | 10,151 | $0.2099 | 61 |
| 8 | longest-regex | sonnet | medium | 3 | 3 | 9 | 294,771 | 334,835 | 432,976 | 12,869 | $0.2568 | 74 |
| 8 | longest-regex | sonnet | high | 3 | 3 | 12 | 448,286 | 504,880 | 1,162,235 | 20,560 | $0.3817 | 140 |
| 8 | longest-regex | sonnet | xhigh | 3 | 3 | 23 | 1,499,969 | 1,593,218 | 2,023,643 | 53,912 | $0.9820 | 474 |
| 8 | longest-regex | sonnet | max | 3 | 1 | 78 | 9,192,853 | 14,472,082 | 14,779,845 | 250,291 | $4.94 | 2,400 |
| 8 | longest-regex | opus | low | 3 | 3 | 7 | 156,068 | 232,259 | 411,587 | 8,183 | $0.3676 | 69 |
| 8 | longest-regex | opus | medium | 3 | 3 | 12 | 412,464 | 495,531 | 721,396 | 18,903 | $0.6978 | 170 |
| 8 | longest-regex | opus | high | 3 | 3 | 17 | 722,672 | 826,481 | 949,151 | 24,409 | $0.9751 | 299 |
| 8 | longest-regex | opus | xhigh | 3 | 2 | 28 | 2,334,607 | 2,473,053 | 2,604,999 | 70,499 | $2.60 | 859 |
| 8 | longest-regex | opus | max | 3 | 0 | 42 | 3,212,228 | 7,434,422 | 11,244,184 | 183,327 | $6.74 | 2,400 |
| 8 | longest-regex | fable | low | 3 | 3 | 10 | 260,280 | 453,857 | 961,352 | 21,177 | $1.49 | 233 |
| 8 | longest-regex | fable | medium | 3 | 3 | 6 | 249,798 | 250,475 | 499,889 | 17,503 | $1.19 | 153 |
| 8 | longest-regex | fable | high | 3 | 3 | 21 | 909,243 | 1,464,503 | 1,561,147 | 51,148 | $3.31 | 1,408 |
| 8 | longest-regex | fable | xhigh | 3 | 3 | 40 | 3,596,483 | 3,826,452 | 4,476,979 | 153,935 | $10.05 | 1,954 |
| 8 | longest-regex | fable | max | 3 | 2 | 31 | 4,050,350 | 5,088,732 | 5,648,515 | 165,080 | $10.48 | 2,043 |
| 9 | inventory | haiku | low | 3 | 0 | 1 | 12,737 | 73,025 | 89,588 | 61,421 | $0.0326 | 204 |
| 9 | inventory | haiku | medium | 3 | 0 | 1 | 71,244 | 72,281 | 136,209 | 60,676 | $0.0306 | 214 |
| 9 | inventory | haiku | high | 3 | 0 | 1 | 98,637 | 99,641 | 223,554 | 88,037 | $0.0443 | 291 |
| 9 | inventory | haiku | xhigh | 3 | 0 | 4 | 276,016 | 558,892 | 604,922 | 512,000 | $0.2603 | 1,628 |
| 9 | inventory | haiku | max | 3 | 0 | 4 | 558,880 | 558,880 | 558,880 | 512,000 | $0.2603 | 1,543 |
| 9 | inventory | sonnet | low | 3 | 3 | 1 | 50,202 | 54,087 | 57,271 | 43,306 | $0.4366 | 220 |
| 9 | inventory | sonnet | medium | 3 | 2 | 1 | 55,169 | 56,971 | 58,490 | 46,189 | $0.4655 | 231 |
| 9 | inventory | sonnet | high | 3 | 3 | 1 | 60,662 | 79,308 | 79,948 | 68,527 | $0.6888 | 351 |
| 9 | inventory | sonnet | xhigh | 3 | 3 | 1 | 95,639 | 104,657 | 113,973 | 93,873 | $0.9423 | 445 |
| 9 | inventory | sonnet | max | 3 | 0 | 4 | 266,707 | 555,592 | 555,592 | 512,000 | $5.24 | 2,303 |
| 9 | inventory | opus | low | 3 | 2 | 1 | 11,353 | 41,081 | 47,045 | 30,232 | $0.6786 | 215 |
| 9 | inventory | opus | medium | 3 | 3 | 1 | 52,070 | 54,324 | 54,362 | 43,474 | $0.8766 | 296 |
| 9 | inventory | opus | high | 3 | 3 | 1 | 53,519 | 53,563 | 54,683 | 42,714 | $0.8614 | 293 |
| 9 | inventory | opus | xhigh | 3 | 3 | 1 | 76,049 | 84,026 | 96,117 | 73,174 | $1.47 | 490 |
| 9 | inventory | opus | max | 3 | 1 | 2 | 277,776 | 277,776 | 394,600 | 256,000 | $5.20 | 2,400 |
| 9 | inventory | fable | low | 3 | 3 | 1 | 50,029 | 50,163 | 59,212 | 37,956 | $1.67 | 279 |
| 9 | inventory | fable | medium | 3 | 3 | 1 | 51,074 | 53,651 | 54,867 | 41,443 | $1.67 | 301 |
| 9 | inventory | fable | high | 3 | 3 | 1 | 68,171 | 71,863 | 72,876 | 59,656 | $2.40 | 433 |
| 9 | inventory | fable | xhigh | 3 | 3 | 1 | 115,174 | 120,199 | 120,485 | 107,989 | $4.33 | 775 |
| 9 | inventory | fable | max | 3 | 0 | 2 | 280,492 | 280,492 | 280,494 | 256,000 | $10.40 | 2,400 |
| 10 | sql-engine | haiku | low | 3 | 3 | 63 | 3,692,299 | 8,867,979 | 11,704,825 | 122,992 | $0.1813 | 1,565 |
| 10 | sql-engine | haiku | medium | 3 | 3 | 32 | 4,209,599 | 4,497,098 | 11,190,029 | 141,058 | $0.1439 | 664 |
| 10 | sql-engine | haiku | high | 3 | 3 | 66 | 9,406,269 | 11,193,252 | 24,109,465 | 174,915 | $0.2391 | 984 |
| 10 | sql-engine | haiku | xhigh | 3 | 3 | 77 | 19,203,116 | 20,508,105 | 23,369,114 | 281,135 | $0.4070 | 1,488 |
| 10 | sql-engine | haiku | max | 3 | 2 | 91 | 19,556,204 | 29,793,218 | 64,395,893 | 443,053 | $0.5657 | 1,971 |
| 10 | sql-engine | sonnet | low | 3 | 3 | 14 | 453,222 | 826,175 | 1,361,144 | 43,261 | $0.7303 | 240 |
| 10 | sql-engine | sonnet | medium | 3 | 3 | 18 | 967,653 | 1,211,127 | 1,419,466 | 52,403 | $0.9211 | 303 |
| 10 | sql-engine | sonnet | high | 3 | 3 | 42 | 3,252,874 | 4,190,329 | 5,883,414 | 85,520 | $1.72 | 628 |
| 10 | sql-engine | sonnet | xhigh | 3 | 1 | 134 | 14,541,202 | 24,656,970 | 28,544,195 | 325,480 | $7.04 | 2,400 |
| 10 | sql-engine | sonnet | max | 3 | 0 | 68 | 15,213,990 | 16,066,979 | 26,618,218 | 282,302 | $5.70 | 2,400 |
| 10 | sql-engine | opus | low | 3 | 2 | 21 | 696,389 | 1,150,906 | 1,287,503 | 31,425 | $1.24 | 271 |
| 10 | sql-engine | opus | medium | 3 | 3 | 48 | 4,326,028 | 4,649,427 | 5,464,777 | 89,104 | $3.83 | 884 |
| 10 | sql-engine | opus | high | 3 | 3 | 70 | 6,128,963 | 8,947,581 | 19,228,841 | 132,475 | $5.80 | 1,389 |
| 10 | sql-engine | opus | xhigh | 3 | 0 | 68 | 12,375,257 | 15,024,229 | 15,869,690 | 258,604 | $10.64 | 2,400 |
| 10 | sql-engine | opus | max | 3 | 0 | 17 | 1,738,027 | 2,174,731 | 2,477,164 | 281,321 | $7.31 | 2,400 |
| 10 | sql-engine | fable | low | 3 | 3 | 24 | 825,467 | 1,736,815 | 1,929,435 | 51,294 | $3.59 | 605 |
| 10 | sql-engine | fable | medium | 3 | 3 | 22 | 1,896,726 | 1,908,028 | 2,137,418 | 76,676 | $5.21 | 906 |
| 10 | sql-engine | fable | high | 3 | 3 | 45 | 6,107,364 | 7,655,873 | 9,109,447 | 179,567 | $12.13 | 2,046 |
| 10 | sql-engine | fable | xhigh | 3 | 0 | 41 | 4,243,194 | 8,715,718 | 10,078,410 | 231,838 | $15.53 | 2,400 |
| 10 | sql-engine | fable | max | 3 | 0 | 6 | 215,095 | 648,150 | 768,495 | 247,525 | $11.94 | 2,400 |

## Totals by model

| Model | Runs | Passed | Total tokens | Fresh input | Cache writes | Cache reads | Output | List price |
|---|---|---|---|---|---|---|---|---|
| haiku | 150 | 122 | 314,509,103 | 3,682 | 6,603,113 | 297,093,790 | 10,808,518 | $9.70 |
| sonnet | 150 | 136 | 204,681,542 | 3,134 | 5,396,883 | 193,040,106 | 6,241,419 | $102.19 |
| opus | 150 | 136 | 145,747,690 | 2,662 | 4,548,743 | 135,797,806 | 5,398,479 | $171.46 |
| fable | 150 | 140 | 101,849,295 | 2,032 | 4,955,821 | 91,099,783 | 5,791,659 | $327.22 |

## Runs to read with care

- L7 ledger, haiku max, repeat 1: stopped: output limit
- L7 ledger, haiku max, repeat 2: stopped: output limit
- L8 longest-regex, sonnet max, repeat 1: stopped: timeout
- L8 longest-regex, sonnet max, repeat 3: stopped: timeout
- L8 longest-regex, opus xhigh, repeat 2: stopped: timeout
- L8 longest-regex, opus max, repeat 1: stopped: timeout
- L8 longest-regex, opus max, repeat 2: stopped: timeout
- L8 longest-regex, opus max, repeat 3: stopped: timeout
- L8 longest-regex, fable max, repeat 1: stopped: timeout
- L9 inventory, haiku xhigh, repeat 2: stopped: output limit
- L9 inventory, haiku xhigh, repeat 3: stopped: output limit
- L9 inventory, haiku max, repeat 1: stopped: output limit
- L9 inventory, haiku max, repeat 2: stopped: output limit
- L9 inventory, haiku max, repeat 3: stopped: output limit
- L9 inventory, sonnet max, repeat 1: stopped: output limit
- L9 inventory, sonnet max, repeat 2: stopped: timeout
- L9 inventory, sonnet max, repeat 3: stopped: output limit
- L9 inventory, opus max, repeat 2: stopped: timeout
- L9 inventory, opus max, repeat 3: stopped: timeout
- L9 inventory, fable max, repeat 1: stopped: timeout
- L9 inventory, fable max, repeat 2: stopped: timeout
- L9 inventory, fable max, repeat 3: stopped: timeout
- L10 sql-engine, haiku max, repeat 1: stopped: timeout
- L10 sql-engine, sonnet xhigh, repeat 1: stopped: timeout
- L10 sql-engine, sonnet xhigh, repeat 2: stopped: timeout
- L10 sql-engine, sonnet max, repeat 1: stopped: timeout
- L10 sql-engine, sonnet max, repeat 2: stopped: timeout
- L10 sql-engine, sonnet max, repeat 3: stopped: timeout
- L10 sql-engine, opus medium, repeat 3: models that ran: claude-haiku-5-5, claude-opus-5-5
- L10 sql-engine, opus xhigh, repeat 1: stopped: timeout
- L10 sql-engine, opus xhigh, repeat 2: stopped: timeout
- L10 sql-engine, opus xhigh, repeat 3: stopped: timeout
- L10 sql-engine, opus max, repeat 1: stopped: timeout
- L10 sql-engine, opus max, repeat 2: stopped: timeout
- L10 sql-engine, opus max, repeat 3: stopped: timeout
- L10 sql-engine, fable xhigh, repeat 1: stopped: timeout
- L10 sql-engine, fable xhigh, repeat 2: stopped: timeout
- L10 sql-engine, fable xhigh, repeat 3: stopped: timeout
- L10 sql-engine, fable max, repeat 1: stopped: timeout
- L10 sql-engine, fable max, repeat 2: stopped: timeout
- L10 sql-engine, fable max, repeat 3: stopped: timeout
