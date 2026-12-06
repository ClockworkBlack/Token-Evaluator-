BUDGET 1,000,000 tokens | RESERVE 100,000 (10%) | SPEND SOURCE MEASURED (test harness)
SESSION sonnet/medium | NEEDS B
# | step | tier | model/effort | est high | done when
0 | setup | - | - | 2 requests | request.md saved
1 | clean 3 CSVs (drop missing units, trim prices, round money to whole dollars) + merge to out/merged.csv with region North/South/West | A | haiku/low | 456,750 | out/merged.csv row count = sum of kept rows, region col has North,South,West
2 | out/top_skus.csv (top 10 SKU revenue) + out/monthly.csv | A | haiku/low | 627,000 | top_skus has 10 rows, monthly total = merged total
3 | out/summary.md revenue by region | B | sonnet/medium | 456,750 | summary totals match merged.csv
4 | final check of all outputs vs request.md | A | haiku/low | 295,500 | all 4 outputs exist, totals reconcile
TOTAL 1,836,000 | FITS no (handoff after step 1 or 2 per gate)
