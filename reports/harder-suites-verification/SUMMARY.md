# Verification run, 2026-12-10 (list-price dollars, MEASURED)

| Suite | Setting | Runs | Passed per run | Cost per run |
|---|---|---|---|---|
| tier3 | Haiku 5.5 low | 4 | 0 (no code block), 8, 9, 11 of 12 | $0.01-0.05 |
| tier3 | Sonnet 5.5 medium | 2 | 11, 12 of 12 | $0.93, $1.11 |
| tier3tools | Haiku 5.5 low | 4 | 4, 4, 4, 4 of 4 | $0.31-0.86 |
| tier3tools | Sonnet 5.5 medium | 2 | 4, 4 of 4 | $0.78, $0.88 |

Verdict: the hardened suites do not separate Haiku low from Sonnet medium. Tier3 failures were C3 (3 of 4 Haiku runs), C2 (2), B3, D3, A1 (1 each); Sonnet missed A1 once. The tools suite was solved by every run. Offline checks: check3 47/47.
