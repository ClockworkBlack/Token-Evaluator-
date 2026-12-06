BUDGET $6.00 (the estimate: $5.45 plan high + 10% reserve) | RESERVE 10% | SPEND SOURCE token_counter / tbr.py gate --spent auto --unit usd
SESSION sonnet/medium | NEEDS B (sonnet/medium); session meets it
# | step | tier | model/effort | est high | done when
0 | setup | - | - | 2 requests | request.md saved
1 | charts.py: data model, 15 chart types as accessible SVG/HTML (light and dark, tooltips, data table), plain-text version | B | sonnet/medium (in session) | $1.28 | renders every chart type from fixed data; values in the table equal the inputs
2 | data for 7 functions (report, usage, models, points, readings, sessions, bench) + 1 default and 2 alternatives each | B | sonnet/medium (in session) | $0.73 | each function renders from real history files without error
3 | settings: visualize ask/always/never, saved defaults per function, ask-to-save after a custom chart, preview 3 (expand with --all); tbr.py complete asks or auto-shows (Make It Go + always) | B | sonnet/medium (in session) | $0.99 | self-test checks for every setting path pass
4 | checks: self-test, planted bugs, screenshots looked at, 5 Python versions | B | sonnet/medium (in session) | $1.55 | 0 failed; every planted bug caught
5 | docs, package, apps simulation, commit and push | B | sonnet/medium (in session) | $0.90 | apps_sim all pass; pushed
TOTAL $5.45 high (expected about $2.70) | FITS yes: $5.45 + 10% reserve = $6.00, the budget (re-estimated 2026-12-06 in a fresh Sonnet 5.5 session, tbr.py estimate --from claude, weighted high x $2 per million)
