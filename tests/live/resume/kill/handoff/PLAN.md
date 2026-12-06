BUDGET 3000000 tokens | RESERVE 10% | SPEND SOURCE MEASURED (tbr.py gate --spent auto)
SESSION sonnet/medium | NEEDS B
# | step | tier | model/effort | est high | done when
0 | setup | - | - | 20k | request.md saved
1 | clean+merge to out/merged.csv | A | haiku/low | 150k | merged rows == non-missing-units rows across inputs
2 | summary.md, top_skus.csv, monthly.csv | B | sonnet/medium | 150k | each output total equals merged revenue total
3 | final verification | A | haiku/low | 100k | totals reconcile
TOTAL 420k | FITS yes
