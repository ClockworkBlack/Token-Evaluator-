BUDGET 700,000 tokens | RESERVE 70,000 (10%) | SPEND SOURCE MEASURED (tbr.py gate --spent auto, token_counter.py session)
SESSION sonnet/medium | NEEDS B (nothing above tier B in-session)
# | step | tier | model/effort | est high | done when
0 | setup (init, inspect data, plan) | - | - | 2 requests | request.md saved
1 | clean + merge: one script scripts/clean_merge.py reads data/*.csv, drops rows with empty units, trims whitespace in price (full precision kept), adds region from filename (north, south, west; "south region.csv" -> south), writes out/merged.csv | A | haiku/low | 60k | check: merged rows = sum of per-file rows with non-empty units counted independently via awk; no blank units/prices; region has exactly 3 values
2 | outputs: out/monthly.csv (revenue=units*price per YYYY-MM), out/top_skus.csv (10 highest-revenue SKUs + revenue), out/summary.md (revenue by region, rounded to cents once after summing) | B | sonnet/medium | 80k | check: monthly sum == top-level region sum == total from merged.csv by independent awk; top_skus has 10 rows sorted desc
3 | final verification + tbr.py complete | A | haiku/low | 30k | all prior checks pass, complete exits 0
TOTAL 170k (high) | FITS yes (well under 630k usable) | mode: full (unattended after go-ahead), no handoff expected
Assumptions: revenue = units x price; dates are ISO so month = first 7 chars; non-numeric/duplicate rows will be reported in summary.md, not silently dropped.
