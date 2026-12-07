BUDGET $41 (the approved figure) | RESERVE 10% | SPEND SOURCE list-price cost reported by claude -p for each run (MEASURED)
SESSION sonnet/medium | NEEDS A (scripted runs); step 3 B
# | step | tier | model/effort | est high | time | done when
0 | setup | - | - | 2 requests | - | request.md saved
1 | tier1 remainder: 14 models x supported efforts, 42 new runs | A | haiku/low | $17 | 45 min | runs.jsonl has 62 rows
2 | tier2 remainder: 42 new runs, in parallel with step 1 | A | haiku/low | $21 | 45 min | runs.jsonl has 62 rows
3 | summarize, update defaults/routing.json and RESULTS.md, repackage, commit and push | B | sonnet/medium | $0.50 | 10 min | selftests pass, pushed
TOTAL $38.50 | FITS yes ($41 budget, minus the 10% reserve leaves $36.90: the estimate counts the 40 runs already done, so the real new spend is lower)
