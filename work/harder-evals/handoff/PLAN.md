BUDGET normal (plan high total plus 10% reserve) | RESERVE 10% | SPEND SOURCE token_counter.py session (MEASURED)
SESSION sonnet/medium | NEEDS opus/high (step 1 only)
# | step | tier | model/effort | est high | time | done when
0 | setup | - | - | 2 requests | - | request.md saved
1 | Design the hard suite: 4 families, 12 tasks, difficulty targets | C | opus/high | 918k | 3 min | design file lists every task with its hidden test and a difficulty target
2 | Build tasks, hidden graders, reference solutions and wrong variants | B | sonnet/medium | 1890k | 6 min | grader passes every reference solution and fails every wrong variant
3 | Pilot on 3 models x 2 reps, medium effort | A | haiku/low | 540k | 12 min | pilot summary written; pass rate per task known
4 | Tune difficulty so no task is solved by all or by none | B | sonnet/medium | 540k | 3 min | every task between 20% and 80% pass in the pilot, or marked as an anchor
5 | Full run: current models x low to xhigh x 3 reps | A | haiku/low | 540k | 90 min | runs.jsonl complete and grader errors = 0
6 | Significance tests, routing update, results page, README | B | sonnet/medium | 540k | 4 min | stats.py compare run for each pair; routing.json and RESULTS.md updated; selftests pass
TOTAL 4968k | FITS yes
