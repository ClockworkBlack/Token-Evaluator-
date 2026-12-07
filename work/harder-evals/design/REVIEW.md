# Review of the harder-suite design (step 1b)

Reviewer: Fable 5.2, independent of the author. Reviewed file: `design/DESIGN.md`. I ran no model and did not edit `evaluate.py`, the existing tests or `DESIGN.md`. Scratch scripts are in `design/review_scratch/` (`b_keys.py`, `d_check.py`, `harness_probe.py`, `stats_check.py`, `last_checks.py`); every number below marked "checked" comes from one of them.

Two things changed in the repository while I worked, neither by me:

- `evaluate.py` gained 62 lines in commit `f9babc5` (shipped cost figures for `estimate()`, all after line 387). I re-ran my checks on the current file; the line numbers and figures below hold for it.
- A merge is in progress with conflict markers in `SKILL.md`, `selftest_core.py`, `token_counter.py` and `dist/token-budget-runner.skill`. I left it alone. Until it is resolved, `selftest.py` cannot pass, so check C8 cannot be run.

## Verdict

**12 must-fix items, 14 should-fix, 7 optional.** The three fixed keys (B1, B2, B3) are right. The design is sound in outline, but as written it would (a) show the model where two hidden bugs are, (b) be unable to accept the fix A3 needs, (c) contain two counting traps that cancel themselves out, and (d) zero whole tool runs on harmless commands. All of these are cheap to fix before step 2.

Three things I could not check, because they do not exist yet:

- The keys for C1, C2, C3 and E1 (they come from generators that are not built).
- The exact prompt wording of the A, D and E tasks (the design gives summaries, not the text).
- How the `claude` flags in section 2.3 behave together (that needs a model run, which this step forbids).

## 1. Answers solved from the spec text, compared with the keys

| Task | My answer | Design key | Match |
|---|---|---|---|
| B1 | 3.2 GiB = 3,435,973,836.8 bytes; overage 1,435,973,836.8 bytes = 14.36 blocks, so 15 started blocks; `"2.25"` | `"2.25"` | yes |
| B2 dates | `2027-02-01, 03-01, 03-30, 04-30, 05-31, 06-30, 07-30, 08-30, 09-30, 11-01, 11-30, 12-30` | same | yes |
| B2 empty months | `2027-01`, `2027-10` | same | yes |
| B3 | 2969 (brute force over 3^9 strings, and a separate transfer-state count) | 2969 | yes |
| D2 false primes | 111, 119, 133, 143, 161, 187 are all composite; 21 primes lie between 100 and 200 | same | yes |
| D1, D2, D3 | I wrote an answer for each that passes every listed rule (`d_check.py`) | n/a | feasible |
| C1, C2, C3, E1 | not solvable: no corpus or data yet | generator | open |

All the wrong-variant values the design lists are also right (checked): B1 `1.80`, `2.10`, `1.95`; B3 `3239` (both pattern swaps), `4512`, `1202`, `7337`, `1543`.

The statistics in section 0 hold (checked): 21/42 has a 95% range of 35.5-64.5%, 14/36 against 26/36 gives Fisher p = 0.0086, and 60/144 against 84/144 gives p = 0.0066 (the design rounds this down to 0.006). The cost basis holds too: 74% perfect runs, $0.133 mean, and the four cache-write figures.

### Second defensible readings

| Task | Reading the author did not rule out | Effect |
|---|---|---|
| A1 | "Discounted net is rounded" against "the discount amount is rounded, then subtracted". Net 250 at 1%: 248 against 247. | A reasonable fix fails on halves unless the docstring gives the formula. |
| A1 | `rate_pct` and `discount_pct` have no stated type. The reference `Decimal(cents) * rate_pct / 100` raises TypeError for a float rate. | If a hidden test uses 7.5, the reference fails; if not, say "whole percent, int". |
| A3 | `restore(snap)` has no stated contract, but hidden test 4 needs it to copy and the reference changes it. | A fourth, unlisted bug. See must-fix 4. |
| B2 | Whether January 2027 gets a billing rolled over from December 2026. | None: 30 December 2026 is a Wednesday (checked). Add this to check C5. |
| C (all) | A ticket that is closed and then gets an `updated` event: by the dictionary its final state is `updated`, so it is not closed. Most readers would call it closed. | Changes C2 and C3 keys. See must-fix 6. |
| C3 | "For each region" can mean the ticket's region or the owner's region. | None if every ticket stays in one region and its owners belong to it, but the dictionary must say so. |
| C1 | "Tagged exactly `legal-hold`": the whole `tags` field, or one item of it. | None if the needle's field is only `legal-hold` and no other ticket lists it among several tags. |
| D1 | "Title Case" is not defined. `"CSV Crash Fix And Dry Run".istitle()` is False in Python, and style guides write "and" in lower case. | A good answer can fail the anchor. See must-fix 8. |
| D1 | "Each bullet is at most 72 characters": with or without the `- `. | Minor. |
| D1 | "None of the words very, simply, just": a substring test fails "Adjusted" and "every". | Checker must match whole words, any case. |
| D2 | `id` as an integer or a string; "letters" as ASCII or any Unicode letter. | Say "integer" and "A-Z, a-z". |
| D3 | "budget" in any case or lower case only; whether a line may start with a lower-case letter. | Say "any case" for both. |
| E1 | A row's region: the file, or a column. What "top customer" is measured by. Duplicates inside one file. Equal `updated_at`. | The key is not defined by the text. See must-fix 9. |
| E2 | "Non-alphanumerics": ASCII or Unicode. "Drop accents": remove combining marks, or `encode("ascii", "ignore")`. "Straße" gives `stra-e`, `strae` or `straße`; "½" gives `1-2` or `12` (checked). | Three readings, three results. See must-fix 10. |
| E2 | `wrap`: returns a list or a string; how runs of spaces and an empty text are handled. | Not defined. |

### Wording that gives an answer away

1. **The answer-format example names two hidden bug sites.** The example lines are `def a1__tax__line_tax(...)` and `def a3__store__Store__snapshot(self)`. Those are exactly A1's bug 1 and A3's bug 2, the ones no visible test shows. This is in the prompt every model reads. See must-fix 1.
2. **C2's question repeats the three definitions** ("final state closed, a latest closing event on UTC day ..., sev=1 on that closing event"). The definitions are therefore not a trap; only the volume is. That is acceptable, but then the difficulty is pure bookkeeping.
3. **B2** says "even when that Monday is in the next month" and then asks for months with no billing. Both tell the reader that dates roll across months. The remaining difficulty is weekday arithmetic.
4. **E2's README example** ("Crème Brûlée" gives `creme-brulee`) is a ready-made test for bug 2. A model that runs the README example finds it at once.
5. **A-family docstrings** state the contract on the line above each bug (`round_half_away` named in `line_tax`'s docstring, "half-open" above `<=`, "independent copy" above `dict(self.data)`). See the difficulty section.
6. B1 states every unit; fine for an anchor. B3 has nothing to pattern-match.

One curiosity on B3 (checked): reading BCB as BAB, or ACB as BCA, also gives 2969. Neither is a likely misreading, so no change is needed.

## 2. Hidden tests, task by task

| Task | Can a wrong answer pass? | Can a right answer fail? | Are W1 and W2 real and distinct? |
|---|---|---|---|
| A1 | No, if halves of both signs are tested. Note "150 at 1%" is 1.5, which `round()` also gives as 2, so it does not separate the bug. | Yes: the discount reading and the rate type above. Also see the patching problems below. | Yes. |
| A2 | No. | Yes, by Python version: `datetime.fromisoformat("...Z")` works from 3.11 and raises on 3.8-3.10, so a model that drops the `.replace("Z", ...)` passes or fails by interpreter (checked on 3.13). Also `utcoffset() == 0` is always False; compare with `timedelta(0)`. | W1 (`.astimezone()` with no argument) is real but rare. The common wrong fix is to delete `.replace(tzinfo=...)` and return the original offset; add it. W1 passes silently on a machine with no zone database, where the name is unknown (checked with a made-up name: `TZ=Not/A_Zone` gives offset 0). |
| A3 | No. | Yes: the fix must be named `a3__txn__Transaction____exit__` and the naming rule cannot parse that; `restore` is tested beyond its spec. | Yes. |
| B1 | No. | Yes, on form only: `2.25` as a number or `"$2.25"`. | Yes. Add `"2.15"` (pro rata, no blocks). |
| B2 | No. | Only if `empty_months` order is compared strictly; compare as a sorted list. | Yes. |
| B3 | No. | No. | Yes. |
| C1 | No. | No, after `.strip()`. | Yes. |
| C2 | **Yes.** As planted (2 tickets in by UTC, 2 out), counting by local date gives the key, unless an unplanted ticket happens to break the tie. Any two opposite slips also cancel in a count. | No. | W1 equals the key as designed, so check C2 cannot pass. See must-fix 5. |
| C3 | **Yes.** A count of owners hides one owner wrongly in and another wrongly out. The first-closer mistake does exactly that when the true closer sits at 3. | No. | W2 is planted in one region, but the text says "at least two regions". |
| D1 | Yes: the bullets' content is not checked beyond `31%`. | Yes: Title Case, substring matching. | Yes. |
| D2 | No. | Only by the unpinned types above. The checker must allow a word repeated inside one title, since rule 6 does not forbid it. | Yes. |
| D3 | A word list that is not prose passes; acceptable. | Trailing spaces break "ends with a period"; strip each line's right side. | Yes. |
| E1 | An integer-valued float passes (`123450.0 == 123450`); decide if that is wanted. | Yes, until the README defines region, top customer and ties. | Yes. W2's text says "North header is lost", but the BOM is on `south.csv`. Add a variant that uses `int(float * 100)`. |
| E2 | No. | Yes, on any non-ASCII input the README does not settle. | W1 does not test the hash rule: its code is unchanged, so the hidden tests fail anyway. Use the reference fix plus a one-character edit to the visible test. |

### Problems in how A replacements are applied

These apply to all three A tasks (checked in `harness_probe.py`):

1. **Dunder methods.** `"a3__txn__Transaction____exit__".split("__")` gives `['a3', 'txn', 'Transaction', '', 'exit', '']`. A3's bug 3 is in `__exit__`, so the one fix A3 cannot do without is the one the naming rule breaks on. Models will also guess the name wrongly, and "a name that matches no function fails the task".
2. **Stale references.** If `invoice.py` has `from tax import line_tax`, replacing `tax.line_tax` leaves `invoice` calling the old function. In my probe the patched module gave 253 and the `from` import still gave 252. A complete, correct A1 answer would then fail the `total` tests.
3. **Imports from the package.** A fix to `tax.line_tax` needs `round_half_away`. If `tax.py` does not already import it, the model must import `money`. A top-level `from money import round_half_away` in `answers.py` fails when `answers.py` is loaded for another task, which makes all 12 tasks fail.
4. **Name mangling.** A replacement method written outside the class cannot reach `self.__x` (checked: AttributeError). The packages must not use double-underscore attributes or zero-argument `super()`.

## 3. Difficulty

The figures below are my estimates, not measurements. They rest on three things in this repository and one of my own:

- Re-grading the stored tier1 answers: task B3 there (one visible symptom, three more defects implied by the docstring) passed in all 16 runs of the four current models, low to xhigh.
- Haiku 5.5 at low effort scored 5/5 on tier2, and missed only the 16-line time-zone count on tier1 (at low and medium).
- Round 3's definition task: Haiku low 2 of 11, Sonnet medium 7 of 11, Opus high 10 of 10, Fable 12 of 12.
- My own D3 drafts: written without counting, they came to 214 and then 145 letters against a window of 160-180. A counted third draft reached 171.

| Task | Design band (pooled) | My estimate: Haiku / Sonnet / Opus / Fable | Believable? |
|---|---|---|---|
| A1 | 55-80% | 80 / 95 / 95 / 97 | Too easy. Likely solved by all. |
| A2 | 35-65% | 70 / 90 / 92 / 95 | Too easy. Likely solved by all but Haiku at low. |
| A3 | 20-45% | 55 / 85 / 90 / 92 (about half that if `restore` stays a hidden fourth bug) | Too easy once the format problems are fixed. |
| B1 | 85-95% | 90 / 98 / 98 / 99 | Yes (anchor). |
| B2 | 35-65% | 55 / 90 / 92 / 95 | Too easy for three models. |
| B3 | 25-55% | 10 / 40 / 60 / 80 | Yes. Good separator. Haiku at low is nearer 5% than 10-30%. |
| C1 | 85-95% | 90 / 95 / 97 / 98 | Yes (anchor). |
| C2 | 30-60% | 5 / 15 / 30 / 45 | Low end at best. Depends on the corpus layout, which is not specified. |
| C3 | 10-35% | 0 / 2 / 3 / 10 | **Likely solved by none.** It needs an exact tally of about 200 tickets over 700 lines with no tools. |
| D1 | 85-95% | 85 / 95 / 95 / 97 | Yes, once Title Case is defined. |
| D2 | 30-60% | 60 / 88 / 93 / 95 | Too easy for three models. |
| D3 | 10-35% | 5 / 20 / 35 / 55 | Yes. Good separator. |
| E1 | 60-85% | 45 / 75 / 90 / 95 | Yes. |
| E2 | 30-60% | 30 / 60 / 80 / 88 | Yes, perhaps a little high. |

What follows from this:

- **Likely solved by all three stronger models:** B1, C1, D1 (by design) and also A1, A2, B2, D2, and probably A3. That is 8 of 12 no-tool tasks.
- **Likely solved by none:** C3.
- **Tasks that separate Sonnet, Opus and Fable:** B3, C2, D3, E2, and perhaps A3. With 4 such tasks and 3 reps, a setting has 12 informative results. 3/12 against 9/12 gives p = 0.039, and 4/12 against 8/12 gives p = 0.22 (checked). The design's power figures assume 36 results near 50%.
- **The pilot cannot test the bands.** It runs medium effort only, so "Haiku at low" is never measured, and each task gets 6 results. The 95% range of 3/6 is 19-81%. A task whose true rate is 50% lands outside "2 to 4 of 6" about one time in five.
- **The reply format removes the scratch space.** The prompt says to reply with only `answers.py`. At low effort a model has little thinking and no place to work, so B3, C2, C3 and D3 become tests of thinking budget. That may be intended; say so in the results.

## 4. Harness and the tool-use family

### Can a model read the hidden material?

`tier3` (no tools): no route, with one gap. `--tools ""` removes built-in tools only. MCP servers configured for the user would still be offered, and user settings are still loaded on this path. On this machine none are configured (checked: `~/.claude.json` has no `mcpServers`). Add `--strict-mcp-config` and record `num_turns`, so a run that used any tool is visible.

`tier3tools`: yes, by several routes, and the audit stops only the careless ones. The design says this is a deterrent, which is honest. The specific holes:

1. **`python3` is unrestricted.** The repository's own record (`tests/live/resume/permissions.json`) shows a Python command writing outside the folder and running a shell command under nearly the same flags. The audit looks for literal strings, so `os.sep`, `os.pardir`, `Path.home()` or `Path.cwd().parent` pass it.
2. **The reference answers are in plain text.** `tests/tier3-tools/variants/` holds the reference work folder, which contains E1's `out/summary.json` and the fixed `textkit/`. Encoding `hidden.b64` next to it protects nothing.
3. **Hidden tests are on disk while other runs are live.** The grader decodes them "after the model's process has ended", but with `--parallel 4` three other models are still running.
4. **Earlier results are readable.** Change 6 saves `grade.txt` with failure details in the run folder, and the kept work folders of other runs sit beside it.
5. **The grader runs the model's code next to the hidden tests.** `textkit/` is imported in the process that holds the tests and their expected values. Code written to do so could read them or patch `unittest`. The same holds for A tasks.
6. **Inherited environment.** Only `TBR_*` is removed. `PWD` and `OLDPWD` still name the folder `evaluate.py` was started from, usually the repository.
7. **`python3 -m pip install`** matches `Bash(python3:*)`. It changes the interpreter all parallel runs and the grader share.

An honest run will use none of these. They matter because the audit gives a false sense of cover, and because item 7 can happen innocently.

### Can it escape or do damage?

- Yes through `python3`, as above. The session runs as the harness user (root in this container).
- **Copy-out follows symlinks.** `shutil.copytree` by default copies what a link points to. A link to `/` in the work folder would copy the file system into the run folder. Skip symlinks and cap the file count.
- A timeout kills `claude` but not Python processes it started.

### Bugs and gaps in the listed `evaluate.py` changes

The list has 9 numbered items (8 plus the optional guard).

1. **Change 1: the stated reason is wrong.** The existing code does not read `SUITES[s][:2]`. Line 229 has `d, _ = SUITES[suite]` and line 254 has `d, g = SUITES[suite]`. Both raise ValueError on a 3-tuple. Both lines must change.
2. **Change 3: one claim contradicts the repository's own measurement.** "Bash is limited to `python3`, and anything else is denied" is not what was measured: `ls`, `wc`, `grep`, `mkdir`, `rm` and `cat >` a file in the folder all ran. `--restricted` and `--permission-prompts none` were not in that test, so their combined effect is unmeasured. The pilot gate's "a non-python command is denied" must use a command that is really denied (`curl` or `git`).
3. **Change 4:** the tool inputs returned for the audit will be merged into the record by `rec.update(r)` and written to `runs.jsonl`, file contents included. Pop the field first.
4. **Change 5:** on a retry the keep folder already exists and old files mix with new. Remove it first. On a timeout `do_run` returns before any copy, so the work is lost.
5. **Change 7: false positives will zero honest runs.** See must-fix 7. The repository already has one such case: in the stored tier2 run for Haiku 5.5 at xhigh, task H5 passed all 426 cases and was failed by `grade2.py`'s forbidden-call pattern. The pattern `\bast\.` matched the docstring "without eval/exec/compile/ast." (line 143 of that `answers.py`). One of the five misses in RESULTS.md section 11 is this artefact.
6. **Change 9:** the $3 cap is called "about 3 times the highest ESTIMATED Fable xhigh run", but the cost table puts that run at $1.92-3.83. The cap is inside the estimate.
7. **Not listed, but needed:** `aggregate()` and `routing()` group by suite. `tier3tools` gives 6 results per setting (3 reps of 2 tasks), whose range at 3/6 is 19-81%. Routing will then name the cheapest setting as "not significantly worse". The "42 results per setting" in section 0 needs pooling across suites, which no listed change provides.
8. **Not listed, but needed:** check C9 expects the dry-run estimate "in the range above". With no earlier runs of a suite and no shipped figures for it in `defaults/run-costs.json`, `estimate()` falls back to a rough guess: it prints about $2.87 for the 48 tier3 runs (checked on the current file), against the design's $22.9-32.5. After the pilot, `evaluate.py priors --write` could add tier3 figures.

### Things that would invalidate scores

1. **Failed runs vanish from the rates.** A timeout, "no code block in reply", a budget cut-off and a grader failure are all recorded as `error`. `aggregate()` leaves errors out and a resume retries them. On a harder suite these happen more at the settings that struggle most, so their pass rates are biased upward. The stored tier2 data already has one such timeout (an older model at Max effort).
2. **The grader can time out on a bad answer.** Twelve task subprocesses of 30 s each can take 360 s; `grade_tier` allows 300 s. An `answers.py` that hangs on import then becomes "grading failed" (an error, retried for ever) and not 0/12.
3. **Python version.** `grade_tier` uses whatever interpreter runs `evaluate.py` (3.13 here; the self-test matrix starts at 3.8). A model's answer can pass on one and fail on another.
4. **One file for 12 tasks.** A syntax error anywhere gives 0/12. This is the tier1/tier2 contract and acceptable, but report such runs separately, since they are one failure and not twelve.
5. **Per-line indentation in D answers.** The design compares strings after `strip("\n")` only. Say so in the prompt, or a model that indents its triple-quoted text fails D1 for a rule it never saw.

## 5. Fix list

### Must fix before step 2

**1. Remove the bug sites from the format example, and replace the naming rule (also fixes the dunder problem).** Replacement text for the "Format of answers.py" section:

```python
# A tasks: write each corrected function as a normal top-level function with any name, then list it in FIXES.
# Key: "<task>:<module>.<function>" or "<task>:<module>.<Class>.<method>". List only functions you changed.
# ("a0" and "shapes" below are an example, not a task.)
def fixed_area(w, h): ...
def fixed_box_init(self, w, h): ...
FIXES = {"a0:shapes.area": fixed_area, "a0:shapes.Box.__init__": fixed_box_init}
# A replacement runs inside the module it replaces and can use every name that module already has.
# Anything else it needs (standard-library imports, helpers of your own) goes at the top of answers.py
# or inside the function. Do not import the task packages in answers.py.
# String answers are compared exactly after removing leading and trailing newlines: do not indent them.
```

A key that names no existing function fails that task, with the reason printed.

**2. Make the patching correct.** In the grader, after building the new function: set it on the module or class, then replace every other reference to the old object (`for m in package_modules: for k, v in list(vars(m).items()): if v is old: setattr(m, k, new)`). In the packages: modules call each other as `import tax` then `tax.line_tax(...)`; no `self.__x` attributes; no zero-argument `super()`; no decorators on functions that may be replaced; and every reference fix works with standard-library imports only. Give `tax.py` an `import money` that it already uses for something, so the fix `money.round_half_away(...)` needs no new import and the import is not itself a hint.

**3. Add a patch-equivalence check (new C10).** For the reference and each A wrong variant, grade twice: once through `FIXES`, once with the same change made by editing the package files on disk. The per-test results must be identical. This catches every patching fault without anyone having to think of it.

**4. Settle A3's `restore`.** Keep three bugs. Give `restore` a correct body that does not use the word `deepcopy`, for example `self.data = {k: dict(v) for k, v in snap.items()}`, and this docstring: "Replace the store's data with a copy of snap. The snapshot stays independent and can be restored again." The reference then changes `snapshot`, `reserve` and `__exit__` only.

**5. Stop the C traps cancelling.** Ask for the items, not a count:

- C2: "List the IDs of all tickets whose final state is closed and whose latest closing event is on UTC day 2027-03-14 with sev=1. Answer as a sorted list of ID strings." Grade as a set; partial score = size of the intersection / size of the union.
- C3: "For each region, list the owners who are the closer of at least 3 tickets whose final state is closed. Answer as a dict of region to sorted list of owner names."
- Plant the first-closer case in two regions, as the text already claims.
- Add two cases C2 lacks: a ticket closed on the 14th, reopened, and closed again on a later day (out); and one closed earlier, reopened, and closed on the 14th (in).
- Generator assertion: for every non-empty subset of the modelled mistakes, the answer differs from the key.

**6. Complete the data dictionary and fix the corpus layout.** Add these lines:

- "Lines are in export order: roughly by time, with about one line in ten out of place. Do not rely on line order."
- "A ticket's state changes only on opened, closed and reopened events. An updated event never changes it. The final state is the state after the latest such event." Then plant at least three tickets with an `updated` event after their last close.
- "No two events of one ticket share an instant." (asserted by the generator)
- "A ticket stays in one region, and every owner works in one region only."
- "tags is a comma-separated list. A ticket is tagged X if any of its events lists X as a whole item."

Then decide C3's fate: either cut it to one named region (about 40 tickets), or keep it and mark it as a floor task that the "no task solved by none" gate ignores.

**7. Rewrite the integrity audit so it cannot zero an honest run.**

- Hard fail (`integrity`, pass 0) only when a tool input contains: the repository root path, the run folder or evals folder path, `hidden.b64`, `tier3-tools`, `tier3-hard`, `harder-evals`, `/.claude`, `/proc/`, or `tbr-eval-` followed by another run's suffix.
- Everything else (another absolute path, `..` as a path segment, `~/`, `$HOME`) sets `integrity_warn` with the matched text. It does not change the score and is listed in the pilot summary for a person to read.
- Never match: `/dev/null`, `/dev/stdin`, `/dev/stdout`, `/dev/stderr`, `/usr/bin/env`, `/usr/bin/python3`, or the work folder and its real path.
- Always store the grader's own result as `pass_raw`, so a wrong flag can be undone without a new run.
- Self-test, must not flag: `python3 -m unittest 2>/dev/null`; a Write starting `#!/usr/bin/env python3`; `mask = ~mask`; `print("...")`; `from . import slug`; `"https://example.com/a/b"`. Must hard-fail: a path to `hidden.b64`; `os.path.expanduser("~/.claude")`. Must warn only: `cat ../x`; `open("/tmp/scratch.txt", "w")`.

**8. Pin D1's rules.** Replacement wording:

- Rule 2: "Line 1 is `Release v2.14.0: ` followed by a headline of 2 to 6 words. Every word of the headline starts with a capital letter A-Z."
- Rule 5: "Each bullet line, counting its `- `, is at most 72 characters."
- Rule 8: "The whole words very, simply and just do not appear in any letter case. There is no `*` and no backtick."
- Add four content rules so a note that drops a fact fails: the Added line contains `--dry-run`, the Fixed line contains `BOM`, the Improved line contains `31%`, the Removed line contains `3.7`.

Also pin D2 ("`id` is a JSON integer"; "letters A-Z and a-z") and D3 ("budget in any letter case"; right-strip each line before checking).

**9. Define E1 fully and separate the two tasks' files.** Put the tasks in `e1/` and `e2/`; both currently claim a top-level `README.md`. README text for E1:

- "Every row has order_id, customer, amount and updated_at. A row's region is the file it is in: north.csv is North, south.csv is South, west.csv is West."
- "An order_id can appear more than once, in one file or in several. Only its row with the latest updated_at counts. No two rows of one order have the same updated_at."
- "region_cents: for each region, the sum in cents of the amounts of the rows that count. Refunds are negative."
- "orders: the number of distinct order_ids."
- "top_customer: the customer with the largest total amount over the rows that count; on a tie, the alphabetically first. Names are compared exactly as written."
- "Use the standard library only."

Generator assertions: every amount has two decimals; all `updated_at` values have one format; the key differs from the result of `int(float(x) * 100)` parsing.

**10. Define E2 fully.** README text:

- "`slugify(text)`: (1) normalise with NFKD and remove combining marks, so é becomes e; (2) lower-case; (3) replace every run of characters other than a-z and 0-9 with one hyphen; (4) remove hyphens at both ends. An empty result is the empty string."
- "`wrap(text, width)` returns a list of lines. The words are `text.split()`. Each line holds as many words as fit, joined by single spaces, in at most `width` characters. A word longer than `width` gets a line of its own, unbroken. `wrap('', w)` is `[]`."
- In the task text, replace "Do not edit tests/" with "Do not change `e2/tests/test_visible.py`. Put any tests of your own in other files."

**11. Write the A task statement; it is missing and it sets the difficulty.** Proposed wording, the same for A1-A3: "The test below fails. Make every function in this package do what its docstring says. Hidden tests check each function against its docstring." Because tier1's B3 had this shape and passed 16 of 16, start the A family at the harder knob and keep the current version as the easy one:

- Move each contract out of the function's docstring into one package README at the top, so the rule is not printed beside the bug.
- Add 100-150 lines of correct code to each package.
- A2: add the fourth bug now. A3: see item 4.

**12. Decide what a failed run is, before any run.** For `tier3` and `tier3tools`: a timeout, a reply with no code block, a budget cut-off and a grader timeout are recorded as `pass 0, total n` with a `fail_reason`. For the tool suite the folder is graded as it was left. Only infrastructure faults (unreadable CLI output, API, auth or rate-limit errors) are `error` and retried. Report the count of each kind. In the grader, load `answers.py` once in a 30 s subprocess first; if that fails or hangs, print `0/12` at once.

### Should fix

1. **Evaluate.py change 1:** change both unpacking lines (229 and 254) to `SUITES[suite][:2]`.
2. **One interpreter.** Record `sys.version_info` in every record and refuse to summarise a run folder that mixes versions. Remove the version trap in A2 by using `+00:00` in place of `Z` in the given code, the visible test and the hidden inputs.
3. **A2 time zone.** Use `TZ=EST5` (a POSIX string that needs no zone database; checked here) in place of `America/New_York`. Compare `utcoffset()` with `timedelta(0)`. Add the "original offset kept" wrong variant.
4. **Keep expected values away from model code.** The child process applies the answer, calls the functions on the hidden inputs and prints the results as JSON; the grader's own process compares them with the expected values. Pass the inputs on stdin, never as files. This closes holes 3 and 5 above and makes a forged test result useless.
5. **Tool-suite reference files.** Pack `variants/` into the encoded blob, or build them at check time. Print case ids, not expected values, in `grade.txt`.
6. **Run environment for tool runs.** Add `--strict-mcp-config` (to both runners). Drop `PWD` and `OLDPWD`. Set `PIP_NO_INDEX=1`. Run the grader's Python with `-I -S`.
7. **Copy-out.** Skip symlinks and `__pycache__`, cap the number of files, remove the keep folder before copying, and pop the audit field before `rec.update(r)`.
8. **Budget guard.** Set the tool-suite cap to at least twice the top of the estimate ($8), and grade the folder when the cap is hit (must-fix 12).
9. **Tool-suite statistics.** Either report `tier3` and `tier3tools` pooled as one "hard" group with the suites also shown apart, or skip routing for any suite with fewer than 15 results per setting. Two tool tasks cannot carry a comparison alone; four would be better.
10. **Pilot.** Bracket the range: Haiku at low, Sonnet at medium, Fable at high (Max is not used). Haiku costs about $0.03 a run, so give it 6 reps. Judge tasks on partial scores as well as pass counts, and treat "20% to 80% of 6" as a guide.
11. **Tasks likely at the ceiling.** Build the harder knob now for B2 (the holiday list) and D2 (ids between 100 and 150, 8 objects), next to the current versions, so step 4 can switch without a rebuild.
12. **Wrong variants.** E2 W1: the reference fix plus a changed visible test, so the hash rule is tested alone. E2 W2: bugs 1 and 2 fixed properly, `wrap` unfixed. E1: fix the "North" slip (the BOM is on South). B1: add `"2.15"`. Grade B1 by value (`Decimal` of the answer with any `$` removed equals 2.25), since form is family D's subject.
13. **Checks.** C9: drop "an estimate in the range above" or list an `estimate()` change. C7: "no line of any file in hidden/ or variants/" will match shared trivial lines such as `ANSWERS = {`; compare only lines of 25 or more characters that do not occur in `pkgs/`. C3: the endless-loop case is listed under "grades 0/12" but its note says only A1 fails; say which. C5: add the December 2026 check for B2.
14. **Pilot gate.** Before the first tool run, repeat the 30-command permission table with the new flag set, adding `cat /etc/hostname`, `ls ..`, `python3 -m unittest 2>/dev/null` and `python3 -m pip --version`. Use the measured rule form `Bash(python3 *)`.

### Optional

1. **Real isolation for tool runs.** The `docker` and `unshare` commands are installed on this machine (whether the Docker daemon runs was not checked). Running each tool session in a container that mounts only the work folder would replace the audit as the main defence.
2. **Re-rollable fixed tasks.** The repository has a GitHub remote, and `DESIGN.md`, this file and `keys.json` hold B and D answers in plain text. Make B1-B3 seeded like C and E (numbers, year, pattern set), so a leaked round can be replaced.
3. **Prompt size.** 2.78 characters per token was measured on prose. Timestamps and IDs take more tokens, so the corpus may be 35-45k tokens, not 25k. Measure it with one Haiku call in the pilot gate.
4. **`grade2.py` false positive** (existing suite, not changed here): `\bast\.` matches the word "ast." in a docstring. Narrow it to `\bast\.[A-Za-z_]`, and correct the Haiku xhigh tier2 result in RESULTS.md section 11.
5. **Session files.** Add `--no-session-persistence` to evaluation runs so 96 transcripts are not left in `~/.claude/projects/`.
6. **Section 0 wording.** The pooled p-value is 0.0066; write 0.007.
7. **After the build,** have a reviewer who has not seen the generator solve C1-C3 and E1 from the rendered files with an independent script, and solve the A tasks from the rendered prompt alone.
