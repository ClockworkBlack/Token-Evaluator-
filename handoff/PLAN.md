BUDGET $19.07 (the estimate: $17.16 plan high + 10% reserve) | RESERVE 10% | SPEND SOURCE token_counter / tbr.py gate --spent auto --unit usd
SESSION fable/medium | NEEDS B (sonnet/medium); session is above it
# | step | tier | model/effort | est high | done when
0 | setup | - | - | 2 requests | request.md saved
1 | charts.py: data model, 15 chart types as accessible SVG/HTML (light and dark, tooltips, data table), plain-text version | B | fable/medium (in session) | $4.45 | renders every chart type from fixed data; values in the table equal the inputs
2 | data for 7 functions (report, usage, models, points, readings, sessions, bench) + 1 default and 2 alternatives each | B | fable/medium (in session) | $2.35 | each function renders from real history files without error
3 | settings: visualize ask/always/never, saved defaults per function, ask-to-save after a custom chart, preview 3 (expand with --all); tbr.py complete asks or auto-shows (Make It Go + always) | B | fable/medium (in session) | $3.11 | self-test checks for every setting path pass
4 | checks: self-test, planted bugs, screenshots looked at, 5 Python versions | B | fable/medium (in session) | $4.67 | 0 failed; every planted bug caught
5 | docs, package, apps simulation, commit and push | B | fable/medium (in session) | $2.58 | apps_sim all pass; pushed
TOTAL $17.16 high (expected about $8.60) | FITS yes: $17.16 + 10% reserve = $19.07, the budget (re-estimated 2026-12-06 in a fresh session, tbr.py estimate --from claude)
