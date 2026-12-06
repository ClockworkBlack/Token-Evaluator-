BUDGET 3000000 tokens | RESERVE 10% | SPEND SOURCE MEASURED (tbr.py gate --spent auto)
SESSION sonnet/medium | NEEDS B
# | step | tier | model/effort | est high | done when
0 | setup | - | - | 2 requests | request.md saved
1 | clean + merge to out/merged.csv | B | sonnet/medium | 300k | row count equals independent count of non-empty-unit rows
2 | summary.md, top_skus.csv, monthly.csv | B | sonnet/medium | 300k | totals by region, by sku and by month all equal merged total
3 | final verification against request | A | sonnet/medium | 200k | all out files exist, 10 skus
TOTAL 800k | FITS yes
