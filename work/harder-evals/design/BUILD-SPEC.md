# BUILD-SPEC (step 2): binding decisions and interfaces

Read DESIGN.md (the base), REVIEW.md section 5 (every item is APPLIED unless this file overrides it), then this file.
This file wins on conflict. Repo root: /home/user/Token-Evaluator-. Branch ccr-67329ae2-cwx5pb. Python 3.8-compatible syntax in graders,
hidden tests and evaluate.py. No model may be run by a builder (no `claude` calls). Do not commit; the orchestrator commits.
Never touch files owned by another builder (ownership below).

## User overrides (all binding)
1. The answer-format example must NOT name hidden bug sites. Use REVIEW must-fix 1 text (fake task "a0", module "shapes").
2. A tasks use `FIXES = {"a3:txn.Transaction.__exit__": fn}`; key `"<task>:<module>.<function>"` or `"<task>:<module>.<Class>.<method>"`.
   Grader patches the function on the module/class AND replaces every other reference to the old object in all package modules (must-fix 2).
3. C2 and C3 ask for sorted ID / owner lists (REVIEW must-fix 5), planted so that each modelled mistake (and every non-empty subset of the
   mistakes) changes the answer; a generator assertion proves it. Grade C2 as set, partial = |intersection|/|union|; C3 dict region -> sorted owner list, partial = regions right / 5.
4. Integrity audit (tool suite): hard-fail only on hidden-material paths (REVIEW must-fix 7 list); everything else sets `integrity_warn` (text list) with no
   change to score. Always store `pass_raw` = the grader's own result. Self-tests per REVIEW must-fix 7 (`python3 -m unittest 2>/dev/null` must NOT flag, etc.).
5. Failure semantics: timeout, reply without a code block, budget cut-off, grader timeout => record `pass 0, total n, fail_reason` (NOT error, not retried;
   for the tool suite the folder is graded as left). Only infrastructure faults (unreadable CLI output, API/auth/rate-limit, spawn failure) are `error` and retried.
   The summary reports counts per fail_reason.
6. SUITES entries may be 2- or 3-tuples. Both unpack sites (tier_prompt `d, _ = SUITES[suite]` and grade_tier `d, g = SUITES[suite]`) use `SUITES[s][:2]`;
   helper `suite_opts(s)` returns the options dict (`{}` for 2-tuples).
7. Tool suite yields enough results: at least 4 tool tasks (E1-E4). `aggregate`/summary also builds a pooled group "hard" = tier3 + tier3tools
   (same model+effort, results summed); `routing()` skips any suite/group with fewer than 15 results per setting (prints a note instead).

## Suites, names, paths
- `tier3`      -> ("tests/tier3-hard", "grade3.py")           no tools, one answers.py, 12 tasks A1-A3, B1-B3, C1-C3, D1-D3
- `tier3tools` -> ("tests/tier3-tools", "grade3t.py", {"tools": True})   4 tasks E1-E4, each in its own folder e1/..e4/ of the work folder

## Grader output contract (both graders)
`python3 grade3.py <folder>`; folder holds `answers.py` (tier3) or the finished work folder (tier3tools).
Line 1: `<basename of folder> <k>/<n>  A1 ok  A2 FAIL ...` (nothing with digits/slash before the k/n). Line 2: `TASKS {"A1": 1.0, ...}` (JSON). Line 3: `SCORE 8.65/12`.
Then failure details: print case ids and reasons, NEVER expected values. An unloadable/hanging/empty answers.py prints `0/12` at once with a reason.
Child-process isolation: the model's code runs in a child (python3 -I, PYTHONHASHSEED=0, TZ=EST5 via time.tzset, 30 s timeout per task, whole-grader budget < 500 s);
the child gets inputs on stdin, prints results as JSON; the PARENT compares with expected values (hidden tests never share a process with model code).
Grader must also run under the oldest available Python (3.8-3.13 syntax-compatible).

## Ownership and interfaces
### H1 (harness): skill/token-budget-runner/scripts/evaluate.py, selftest_eval.py (and selftest.py registration if needed)
Implements all of DESIGN 2.3 as corrected by REVIEW (sections 4 and 5) and the user overrides: SUITES 3-tuples + suite_opts; TOOL_OVERRIDE prompt;
cli_runner(prompt, model, effort, cwd, timeout, tools=False) with flags actually verified against `claude --help` (check `--restricted`, `--permission-prompts`,
`--tools`, `--allowedTools`, `--strict-mcp-config`, `--no-session-persistence`, `--max-budget-usd`; if a flag does not exist in 2.1.337 use the nearest real one and note it);
env scrub (drop TBR_*, PWD, OLDPWD; set PIP_NO_INDEX=1); do_run passes tools=True only for tool suites (stand-ins keep the 5-arg signature);
NDJSON parse (`parse_cli_json` accepts stream-json; tool inputs returned in a separate field that is POPPED before rec.update and never written to runs.jsonl,
only counts `tool_calls`, `requests`, `integrity`, `integrity_warn`); copy `<suite>/given/` into the work folder; after the run copy the folder (skip symlinks and __pycache__,
cap 300 files, 1 MB each, rmtree keep folder first) to `<rundir>/answers/<suite>-<model>-<effort>-<rep>/` and grade the copy; parse `TASKS`/`SCORE` into rec["tasks"], rec["score"];
save grade.txt in keep folder; record python version (`py`); summarize refuses to mix versions in one folder (clear message); fail semantics (override 5);
grader timeout 600 and a clear fail_reason; `--max-usd-per-run`; `--runner api` with a tool suite refused; CLI/help text lists tier1, tier2, tier3, tier3tools, custom;
pooled "hard" group; routing skip rule (<15 results per setting). For a tool suite the prompt is `TOOL_OVERRIDE` + body of `tests/tier3-tools/TASKS.md`.
Integrity audit per override 4; the audit module function `audit_tool_inputs(inputs, workdir, rundir) -> (hard_reason_or_None, warn_list)` is unit-testable.
selftest_eval.py additions: stand-ins for tools mode (reference outputs via `python3 tests/tier3-tools/build3t.py variant ref <dest>`), stand-in with hard-fail path,
warn-only cases, REVIEW must-fix 7 self-test strings, tasks/score parsing, fail-vs-error semantics, SUITES 3-tuple unpack, tier1/tier2 records unchanged, pooled group + routing skip.
Until H2/H3 finish, test with throwaway stub graders in a temp dir (monkeypatch ev.SUITES / ev.ROOT); the real-suite integration tests are added when the real files exist
(poll for tests/tier3-hard/variants/ref/answers.py and tests/tier3-tools/build3t.py; if absent when you are otherwise done, finish and say exactly which tests remain).
Must not break `python3 skill/token-budget-runner/scripts/selftest.py` (run it; report result).

### H2a (tier3 framework + family A): tests/tier3-hard/{build3.py, grade3.py, check3.py, pkgs/a1..a3, hidden/ (A tests), variants/ (A parts, assembled ref/ and wrong variants), TASKS.md, keys.json}
Owns assembly: build3.py renders TASKS.md = heading + instruction paragraph (dropped by tier_prompt) + body with: A task statement (REVIEW must-fix 11 wording), package READMEs/code,
A-family prompts, then B/C/D sections taken from H2b's module, then the final "Format of answers.py" section. Writes keys.json and variants/ (ref + all wrong variants as answers.py files).
check3.py implements C1-C10 for BOTH suites (C10 = patch-equivalence per REVIEW must-fix 3; tier3tools parts call H3's build3t.py/grade3t.py; if H3 is not ready yet, structure the check so
its tool half runs when files exist and report). A design per REVIEW must-fix 2/4/11, should-fix 2-4, 11-13. Harder knob for A (README contract, +100-150 lines correct code, A2 four bugs, A3 three bugs with restore as specified).
Also build the "harder knob" alternates for B2 and D2 as env-selectable (BUILD3_KNOB=b2hard,d2hard) next to the default.
### H2b (families B, C, D): tests/tier3-hard/bcd.py (single module, stdlib only, importable by build3.py/grade3.py/check3.py), plus tests/tier3-hard/corpus parsers inside check helpers as needed
API (all required):
- `PROMPT`: dict task id (B1..D3) -> markdown section text (C section contains the data dictionary and the full rendered corpus; may be a callable cached result). `FORMAT_ANSWERS`: the ANSWERS example block (types only, no hidden info) for b1..d3 and the D "do not indent" note.
- `REF`: dict task -> reference value (python object as it appears in ANSWERS). `KEYS`: JSON-able dict of keys/ground truth.
- `GRADE`: dict task -> fn(value) -> (score 0..1, detail string); pure, stdlib, never raises (any exception => (0.0, reason)). Pass = score == 1.0.
- `WRONG`: dict task -> {"w1": value, "w2": value, ...extra} each must grade < 1.0 (and differ from REF); keep REVIEW's extra values (B1 "2.15", etc.).
- `HARD_KNOB`: dict "b2hard"/"d2hard" -> replacement PROMPT/REF/GRADE/WRONG bundle.
- `selfcheck()` runs C5 (two-way key computation, generator assertions incl. subset-of-mistakes assertion for C2/C3, December-2026 check for B2) and returns a list of failures.
Defaults: D1 per REVIEW must-fix 8; D2/D3 pinned types; B1 graded by Decimal value; B2 empty_months compared sorted; each checklist item has a `# spec:` comment quoting the prompt sentence it enforces (C6).
Corpus: seeded, fixed seed; data dictionary per REVIEW must-fix 6; C3 decision: KEEP C3 but cut the corpus to about 450 event lines / 130 tickets so C3 is tractable; mark C3 as `floor task` in a constant `FLOOR_TASKS = ["C3"]` (the no-task-solved-by-none gate ignores it). Generated text must avoid colliding with the A packages.
### H3 (tool suite): tests/tier3-tools/{TASKS.md, given/e1..e4/, grade3t.py, hidden.b64, build3t.py}
build3t.py: generator (seeded) for given/ and the hidden blob; `python3 build3t.py variant <name> <dest>` writes a full work folder for variants `given`, `ref`, `e1w1`, `e1w2`, `e2w1`, `e2w2`, `e3w1`, `e3w2`, `e4w1`, `e4w2` (built at check time, not stored in plain text in the repo);
`python3 build3t.py build` regenerates given/, hidden.b64, TASKS.md. Tasks: E1 (three messy CSVs, REVIEW must-fix 9 README text), E2 (textkit, REVIEW must-fix 10 README text, hash check of tests/test_visible.py relative to e2/), plus two NEW tasks E3, E4 you design
(different skills: e.g. a log/config transform with a trap in the spec, and a small multi-module bug fix with a README contract; each mid difficulty, deterministic, fully specified, graded by hidden cases with partial score = cases passed / total).
Each task lives in its own folder, with its own README, the work folder holds e1/ ... e4/. grade3t.py: output contract above; decodes hidden.b64 into its own temp dir at grading time; runs model code in child processes with `python3 -I -S`; compares in the parent; prints case ids not expected values (REVIEW should-fix 5).
Variant requirements: W1/W2 per REVIEW should-fix 12 (E2 W1 = reference fix + changed visible test; W2 = bugs 1,2 fixed, wrap unfixed; E1 W2 `int(float*100)`), analogous pairs for E3/E4. Provide `python3 grade3t.py <folder>` self-contained; also a `selfcheck` command used by check3.py that asserts: ref 4/4, each wrong variant exactly 3/4 failing its own task, given 0/4, empty folder 0/4, key computed two ways (E1 generator vs independent csv/Decimal script, E3/E4 similarly).
Prompt (TASKS.md body, after the dropped heading + paragraph) must fully specify where outputs go, the fixed rule "Do not change `e2/tests/test_visible.py`", and that the final reply is not graded; no hidden info. About 1.5k tokens.

## Checks (all must pass before any model run; check3.py is the entry point)
C1 reference passes (12/12 and 4/4); C2 each wrong variant fails exactly its own task (24 tier3 + 8 tools), buggy packages and given/ fail; C3 robustness (empty, import error, endless loop in A1 fn, ANSWERS missing, empty folder) with k/n first line; C4 determinism (two gradings byte-identical; under TZ=EST5 the `.astimezone()` variant fails);
C5 keys two ways; C6 spec coverage (`# spec:` comment on every hidden test/checklist item); C7 nothing hidden in prompt (lines >= 25 chars not in pkgs/, A code byte-identical, size <= 40k tokens at 2.78 chars/token, tool given/ has no hidden material);
C8 harness integration (selftest_eval + selftest.py); C9 dry-run plan counts (12 pilot-style runs, 48 per suite full, no max effort); C10 patch-equivalence for ref and each A wrong variant (FIXES vs edit-on-disk give identical per-test results).
Output of check3.py goes to work/harder-evals/handoff/checks/check3-<date>.txt. All numbers in reports are MEASURED (state how) or ESTIMATED.
