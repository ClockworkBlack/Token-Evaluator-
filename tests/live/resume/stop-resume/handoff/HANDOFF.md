# HANDOFF Clean and merge regional sales CSVs 2026-12-06 | ROOT /tmp/tbr-e2e-vj9zi3c2/task
## Original request
handoff/context/request.md (verbatim)
## Decisions and constraints
handoff/context/decisions.md (verbatim): regions named North, South, West in every output; all money rounded to whole dollars; session budget cut to 390,000 for the earlier session, 700,000 per session after reset; unattended, on STOP seal handoff and end, no scheduling.
My own decisions: revenue = units x price, computed from full-precision handoff/work/clean_full.csv and rounded once after summing. Scripts live in handoff/work/.
## Done
Step 1: out/merged.csv (1,176 rows kept of 1,200; 24 missing-units rows dropped; 392 per region). Evidence handoff/checks/step-1.txt.
Step 2: out/top_skus.csv (10 rows, descending), out/monthly.csv, handoff/work/region_totals.csv. Awk recount matched: region sum = monthly sum = SKU sum = 588,832. Evidence handoff/checks/step-2.txt.
Step 3: out/summary.md (North 201,466; South 192,187; West 195,179; total 588,832; rows kept/dropped). Scripted compare passed. Evidence handoff/checks/step-3.txt.
## In progress
none. Step 4 was refused by the gate before starting. handoff/work/check4.sh was not written.
## Remaining steps
Step 4 | A | haiku/low | est high 40k plan (gate measured 151k at current context) | confirm all four out/ files exist, are non-empty and have correct headers (merged: region,date,sku,units,price; top_skus: sku,revenue; monthly: month,revenue); then tbr.py complete exits 0.
## Next action
In a fresh session run python3 /tmp/tbr-e2e-vj9zi3c2/task/.claude/skills/token-budget-runner/scripts/tbr.py status, gate step 4 with --budget 700000, write and run the check via tbr.py check 4, then tbr.py log 4 and tbr.py complete.
## Open questions
none
## Budget
Spent MEASURED 544,783 tokens over 12 requests in this session (tbr.py gate --spent auto) against 700,000 (630,000 after 10% reserve). Gate STOP: step 4 high 151,363 would reach 696,146. Plan reading and reset time: not measured. Nothing scheduled, per user.
## Resume prompt
Use the token-budget-runner skill. Resume the task in /tmp/tbr-e2e-vj9zi3c2/task: run python3 /tmp/tbr-e2e-vj9zi3c2/task/.claude/skills/token-budget-runner/scripts/tbr.py status and continue from what it prints. Budget: 700,000 tokens per session.
