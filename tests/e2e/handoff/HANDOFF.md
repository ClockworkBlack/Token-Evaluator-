# HANDOFF Regional sales cleanup 2026-12-06 | ROOT /home/claude/tbr-test/e2e
## Original request
handoff/context/request.md (verbatim)
## Decisions and constraints
handoff/context/decisions.md (North/South/West in every output; round money to whole dollars). Own decision: revenue = units*price rounded per row to whole dollars; price column also rounded to whole dollars in merged.csv. Totals later sum the per-row rounded revenue column.
## Done
Step 1: out/merged.csv (1176 rows, 392 per region, columns date,sku,units,price,revenue,region); evidence handoff/checks/step-1.txt. Script scripts_work/clean.py.
## In progress
Nothing half-done.
## Remaining steps
2 | top_skus.csv (10 highest-revenue SKUs) + monthly.csv | A haiku/low | 627,000 | top_skus 10 rows, monthly total = merged total
3 | summary.md revenue by region | B sonnet/medium | 456,750 | totals match merged.csv
4 | final check vs request.md | A haiku/low | 295,500 | all 4 outputs exist, totals reconcile
## Next action
Run tbr.py gate for step 2, then build out/top_skus.csv and out/monthly.csv from out/merged.csv (month = date[:7]).
## Open questions
none
## Budget
Spent 420,000 of 1,000,000 MEASURED (test harness); plan reading and reset time: not available (no statusline log, no /usage reading).
## Resume prompt
Use the token-budget-runner skill. Resume the task in /home/claude/tbr-test/e2e: run tbr.py status, then tbr.py verify, then continue from handoff/HANDOFF.md. Budget: 1,000,000 tokens.
