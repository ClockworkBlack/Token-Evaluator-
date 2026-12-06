BUDGET 3 points of seven_day (= $20.43 at the lowest measured $6.81 a point) | RESERVE 10% | SPEND SOURCE token_counter / tbr.py gate --spent auto --unit points
SESSION opus/high | NEEDS B (sonnet/medium); session is above it
# | step | tier | model/effort | est high | done when
0 | setup | - | - | 2 requests | request.md saved
1 | charts.py: data model, 15 chart types as accessible SVG/HTML (light and dark, tooltips, data table), plain-text version | B | opus/high (in session) | $6.00 | renders every chart type from fixed data; values in the table equal the inputs
2 | data for 7 functions (report, usage, models, points, readings, sessions, bench) + 1 default and 2 alternatives each | B | opus/high | $2.50 | each function renders from real history files without error
3 | settings: visualize ask/always/never, saved defaults per function, ask-to-save after a custom chart, preview 3 (expand with --all); tbr.py complete asks or auto-shows (Make It Go + always) | B | opus/high | $2.50 | self-test checks for every setting path pass
4 | checks: self-test, planted bugs, screenshots looked at, 5 Python versions | B | opus/high | $3.00 | 0 failed; every planted bug caught
5 | docs, package, apps simulation, commit and push | B | opus/high | $2.00 | apps_sim all pass; pushed
TOTAL $16.00 high (expected about $8) | FITS yes: $16.00 + 10% reserve < $20.43
