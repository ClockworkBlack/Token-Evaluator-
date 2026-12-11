# Routing: model and effort, the detail

SKILL.md section 4 gives the tiers and the role table. This file gives the evidence behind them and how to run an evaluation.

## Where the defaults come from

- The routing defaults live in `skill/token-budget-runner/defaults/routing.json`. `tbr.py` and `evaluate.py` read it. It is built from the model x effort evaluation in `tests/eval-mass/` (current models x all five efforts, tier1 and tier2 suites).
- Every result there is labelled with its sample size (n). A small n is a hint, not a finding: say "n=1 per setting" when quoting it.
- When `routing.json` is missing or has no row for a task type, use the tier table in SKILL.md.
- Never quote a pass rate, price or time that is not in those files or measured in this session.

## Changing a default

Change a model or effort choice only when `stats.py compare` finds a significant difference: p < 0.05 and at least 5 runs on each side. Otherwise say "no significant difference yet (n=...)" and keep the current choice. This holds for calibration, check-ins and auto-switching alike.

## Evaluating models and efforts

- All models and efforts on the standard suites: `evaluate.py run --suite tier1 --models all --efforts all --reps 1 --parallel 4`. `--models current` for the newest of each family.
- Harder ladders: `--suite tier4` (no tools, ten families, climbed until a stop rule; staged with `tests/tier4-ladder/chain4.py`) and `--suite tier4tools` (with tools, certificate ladders). Results: RESULTS.md section 14.
- A custom task: `evaluate.py run --suite custom --task "<text>"` (or `--task-file F`), graded by `--check "<shell command reading answer.txt>"`, `--expect "<exact text>"` or `--judge <id:effort> --rubric "<text>"`.
- Future or unlisted models: pass the id (`--models claude-new-model-1`); it goes straight through.
- Older models run on the subscription through `claude -p --model <id> --effort <level>`; `--runner api` uses an API key instead. A requested id that runs a different model is flagged (opus-4-1 silently runs opus-5-5; sonnet-4-5 errors).
- Cost first: `evaluate.py estimate --models ... --efforts ... --suite ...` before any big matrix. Other sessions share the same plan, so size the matrix as a share of what is left and ask for a /usage reading first, as a card (`tbr.py cards reading`).
- Results: `evaluate.py summarize <run folder>` prints pass rate with its range, median tokens, time and list price per setting, and writes `routing.json` in the run folder. Chart it with `charts.py render --function model_effort_eval`.
- `tests.auto` on: run the evaluation tests you judge useful without asking. Ask, or off: ask first, or do not run.

## Evidence from earlier testing (short tasks only)

- Tier B work that an automated test fully checks may start at haiku/low: in testing, Haiku at low effort passed 22 of 22 hidden-test coding and reasoning tasks, the same as Opus at high, and followed a ten-rule data specification exactly in 3 of 3 runs. Work only a person reviews stays at sonnet/medium.
- Read the documentation beside the data first. Where the answer depended on a definition the request did not state, Haiku low was right in 2 of 11 runs, Haiku high 4 of 10, Sonnet medium 7 of 11, Opus high 10 of 10. With one sentence telling it to read the documentation, Haiku low, Haiku high and Sonnet medium were each right in 8 of 8, for one more request, at about 0.4 cents a run on Haiku against 10 cents on Opus.
- The tiers are a margin, not a measured need. On six of seven short task kinds, Haiku low was right in 30 of 34 runs, and Haiku high, Sonnet medium and Opus high in 90 of 90 between them. Fable 5.2 was right in 36 of 36 runs at low to xhigh effort; effort changed neither score nor price there, and a run cost about twice an Opus run. Long design work was not tested. Do not claim a stronger model was needed where it was not shown.

## Subagents

- Pass `model` and `effort` on every Agent call, or set them in the subagent's frontmatter. A subagent on another model does not take the session's effort: Haiku and Opus subagents started without one ran at medium in a low-effort session.
- Check once that `CLAUDE_CODE_EFFORT_LEVEL`, a `maxEffortLevel` setting or `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` isn't overriding them. Confirm what ran with `token_counter.py --since 15m --by model` and `--by effort`.
- Subagents write results to files and return the path plus at most 5 lines.
- Keep full precision in intermediate files; round once, at the end, after summing. Total money in Python (awk's plain `print` keeps six significant digits).
