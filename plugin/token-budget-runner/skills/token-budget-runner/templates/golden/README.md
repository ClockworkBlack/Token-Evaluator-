# Golden set kit

A golden set is a list of inputs whose correct outputs you have verified yourself. You run it on every change
(a new prompt, a new model, a new effort, a new script) and it tells you whether anything that used to be right is now wrong.

What this can and cannot do: no amount of testing proves a 0% error rate. This kit drives the **measured** error on the
set to 0 and **bounds** the true rate: if all n runs pass, the true miss rate is below about 3/n at 95% confidence
(the rule of three; 300 clean runs bound it under 1%, 3000 under 0.1%).

## Files

- `cases.jsonl`: one case per line. Two examples are included; replace them.
- `check_golden.py`: runs every case and prints the pass rate with a 95% range. Exit code 1 on any miss.
- `human_review.md`: checklist for output only a person can judge, with double-scoring and a disagreement log.
- `.github/workflows/golden.yml`: runs `check_golden.py` in CI. Disabled until you enable it (read the comments in it).

## Add a case

One JSON object per line in `cases.jsonl`:

```
{"id": "invoice-total-3", "task": "<the exact prompt>", "check": "python3 {KIT}/checks/invoice.py answer.txt", "note": "why this case exists"}
{"id": "capital-france", "task": "Reply with only the capital of France.", "expect": "Paris"}
```

- `id`: letters, digits, `.`, `_`, `-`. Unique. Never reuse an id for a different case.
- `task` (or `task_file`, a path inside this folder): the prompt, exactly as the model will get it.
- Exactly one of `expect` (the whole reply must equal this text, after trimming) or `check` (a shell command run in a
  folder that holds the reply as `answer.txt`; pass means exit code 0). `{KIT}` in a check becomes this folder.
- Optional `models`, `efforts`, `reps` to override the run settings for one case.

Rules that keep the set honest:

1. Verify the expected output yourself, from a source other than the model. If you cannot verify it, it is not golden; send it to `human_review.md`.
2. Prefer checks that test a property (the total equals the sum of the lines) over a single exact string, so a correct answer worded differently still passes.
3. Cover the failure modes you have seen, the edge cases, and a few cases that should be refused or answered "unknown".
4. Every miss you ever find in real use becomes a new case the same day, with the correct output. The set only grows.
5. Version it: commit `cases.jsonl` and tag releases (`golden-v3`). Never edit an old case to make a failing run pass; add a new case and explain in `note`.
6. Keep it out of the model's reach: never paste cases into a prompt, a CLAUDE.md, a memory file, a skill or a repo the model reads while working. A model that has seen the answers measures memory, not skill. Keep a second, private holdout set you never run during development and run it only before a release.

## Run

```
python3 check_golden.py --validate                       # check the file only, no model calls
python3 check_golden.py --models claude-sonnet-5-5 --efforts medium --reps 3
python3 check_golden.py --models claude-haiku-5-5,claude-sonnet-5-5 --efforts low,medium --only invoice-total-3
```

Pin exact model ids (as above), not aliases, so a silent model update cannot change what you measure.
`check_golden.py` finds `evaluate.py` from the token-budget-runner skill; pass `--evaluate PATH` or set `TBR_EVALUATE` if it cannot.
Results are written under `results/<timestamp>/<case id>/runs.jsonl`; add `results/` to `.gitignore` or keep it, your choice.

## Read the results

```
claude-sonnet-5-5 at medium: 58 of 60 passed (97%, 95% range 89% to 99%)
  MISS: case invoice-total-3 on claude-sonnet-5-5 at medium (rep 2)
```

- A miss is a real finding. Open `results/.../runs.jsonl`, find out why, and fix the prompt, the checker or the case (if the case was wrong, say so in `note`).
- The 95% range is wide for small n. 20 runs with 0 misses still allows a true rate near 15%.
- When everything passes you get the rule-of-three line. That is the honest claim: "measured 0 misses in n runs; true rate below 3/n".
- Exit codes: 0 all passed, 1 at least one miss, 2 something could not be scored (a timeout is not a pass).

## Go further

- Run the cheapest setting that passes, three times per case, and take the majority, when a single run is not reliable enough.
- For high-stakes output add an independent review by a stronger model (for example claude-fable-5-2 at xhigh effort) that sees only the task and the output, never how it was made.
- Turn on the CI workflow so every change is checked the same day.
- Save your defaults once, so every session starts with them: `python3 prefs.py set x.gaps.golden.models claude-sonnet-5-5 --scope project`, and likewise `x.gaps.golden.efforts` and `x.gaps.golden.reps` (use `--scope alltime` for All Time). `report.py gaps --scaffold` writes them into `check_golden.py`.
