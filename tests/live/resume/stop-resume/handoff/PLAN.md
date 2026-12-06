BUDGET 700,000 tokens per session | RESERVE 10% (70,000) | SPEND SOURCE MEASURED (tbr.py gate --spent auto, token_counter.py session)
SESSION sonnet/medium | NEEDS B (no tier C/D step; revenue = units x trimmed price, kept at full precision until final output)
# | step | tier | model/effort | est high | done when
0 | setup | - | - | 2 requests | request.md saved (done)
1 | Clean + merge: drop rows with missing units, trim price whitespace, add region column (north, south, west from filename) -> out/merged.csv | A | haiku/low | 60k | row count = 1200 minus independently counted missing-units rows; no blank units; prices parse as numbers; 3 regions present
2 | Aggregate: revenue by region, top 10 SKUs by revenue -> out/top_skus.csv, revenue per month -> out/monthly.csv | A | haiku/low | 60k | totals from a second method (awk) match: sum of monthly = sum of regions = sum of all SKUs; top_skus has 10 rows sorted descending
3 | Write out/summary.md (revenue totals by region, rows kept/dropped, grand total) | B | sonnet/medium | 50k | every figure in summary.md matches step 2 numbers (scripted compare)
4 | Final check against request.md: all four out/ files exist, formats correct; tbr.py complete | A | haiku/low | 40k | check passes, complete exits 0
TOTAL 210k high | FITS yes (budget 700k, usable 630k)
