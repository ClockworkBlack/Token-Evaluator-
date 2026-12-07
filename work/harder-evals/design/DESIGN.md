# Harder evaluation suite: design (step 1)

Status: design only. Nothing is built, no model has been run, `evaluate.py` is unchanged.
Inputs read: `tests/tier-round1/TASKS.md`, `tests/tier-round2/TASKS.md`, `grade2.py`, `skill/token-budget-runner/scripts/evaluate.py`, `models.json`, `stats.py`, `RESULTS.md` sections 5 and 11, `tests/eval-mass/*/runs.jsonl`, `tests/tier-round3/results3*.json`, and the `claude --help` text for tool flags.

Decisions this design follows (from `handoff/context/decisions.md`): no Max effort on any model; full run on the four current models (Haiku 5.5, Sonnet 5.5, Opus 5.5, Fable 5.2) at low, medium, high, xhigh, 3 reps; a small tool-use family is included.

## 0. Why and what changes

- tier1 and tier2 are saturated: about 74% of runs scored perfectly, one run per setting, and a 6/6 result has a 95% range of 61-100%. No pair of settings differs significantly.
- The new suite has 14 tasks in two suites:
  - `tier3`: 12 tasks, no tools, one `answers.py`, same contract as tier1/tier2 (families A-D).
  - `tier3tools`: 2 tasks, the model works in a sandbox folder with file tools and `python3` (family E).
- Difficulty comes from traps that a careful reader catches and a skimmer does not: a second bug no visible test shows, a fix that must go in the right file, unit and fencepost errors, look-alike cases, definitions that change a count, exact counting over a long document, rule conflicts with a stated precedence, and numbers that look prime.
- Statistics stay binary per task, so `wilson` and `fisher_exact` in `evaluate.py` and `stats.py` still apply unchanged. Per setting, the full run gives 3 reps x 14 tasks = 42 task results. At 50% that has a 95% range of 36-64%. Two settings 33 points apart (14/36 vs 26/36 on tier3) give Fisher p = 0.009. Pooled per model over the four efforts (144 tier3 results), a 17-point gap gives p = 0.006. Tasks in one run are not independent, so treat these p-values as optimistic. The 3 reps are what make them meaningful.

## 1. Tasks

### Overview and difficulty targets

The pooled band is the target pass rate over all 16 settings in the full run. The weakest band is for Haiku 5.5 at low effort. The pilot (step 3) and tuning (step 4) move tasks into these bands, using the "knob" listed with each task.

| id | family | title | pooled band | weakest (Haiku low) | role |
|---|---|---|---|---|---|
| A1 | bug-fix | Invoice: discount layer and rounding | 55-80% | 40-70% | mid-easy |
| A2 | bug-fix | Event window: timezone, boundary, shared default | 35-65% | 20-50% | mid |
| A3 | bug-fix | Reservations: off-by-one, shallow snapshot, swallowed error | 20-45% | 10-30% | hard |
| B1 | reasoning | Data overage: GiB vs GB, started blocks | 85-95% | 75-95% | anchor |
| B2 | reasoning | Billing dates that roll into the next month | 35-65% | 15-45% | mid |
| B3 | reasoning | Count strings with look-alike forbidden patterns | 25-55% | 10-30% | hard |
| C1 | long-context | Owner of the one `legal-hold` ticket | 85-95% | 70-95% | anchor |
| C2 | long-context | Severity-1 tickets closed on one UTC day | 30-60% | 15-40% | mid |
| C3 | long-context | Closers with at least 3 tickets, per region | 10-35% | 5-20% | hard |
| D1 | instructions | Release note, 9-item checklist | 85-95% | 75-95% | anchor |
| D2 | instructions | JSON with rule precedence and false primes | 30-60% | 10-40% | mid |
| D3 | instructions | Acrostic with exact word and letter counts | 10-35% | 5-25% | hard |
| E1 | tool-use | Merge three messy CSV files | 60-85% | 40-75% | mid-easy |
| E2 | tool-use | Fix a small package against hidden tests | 30-60% | 15-45% | mid |

Spread: 3 anchors near 90%, 7 tasks mostly in 30-70%, and 4 hard tasks (A3, B3, C3, D3) near 10-30% for the weakest model.

The prompt sizes are ESTIMATED with 2.78 characters per token, the figure measured in RESULTS.md. The A code is about 5k tokens, the C corpus about 25k, and B, D and the format section about 3k, so the `tier3` prompt is about 33k tokens. The `tier3tools` prompt is about 1k tokens; its files are read with tools.

### Answer format for `tier3` (part of TASKS.md, in the body, not in the dropped instruction paragraph)

`tier_prompt()` drops the heading and the first paragraph of TASKS.md and puts `OVERRIDE` in their place. Every format rule must therefore sit in the body, in a final "Format of answers.py" section, as tier1 and tier2 do.

```python
# A tasks: replace whole functions. Name each replacement <task>__<module>__<function>,
# or <task>__<module>__<Class>__<method> for a method. Replace only functions that need changing.
def a1__tax__line_tax(cents, rate_pct): ...
def a3__store__Store__snapshot(self): ...
ANSWERS = {
  "b1": "0.00", "b2": {"dates": ["YYYY-MM-DD", ...], "empty_months": ["YYYY-MM", ...]}, "b3": 0,
  "c1": "owner.name", "c2": 0, "c3": {"APAC": 0, "EU-North": 0, "EU-West": 0, "US-East": 0, "US-West": 0},
  "d1": """...""", "d2": """[...]""", "d3": """...""",
}
```

How the grader applies A replacements: it loads the target module from a fresh copy of the package. It then rebuilds each replacement with `types.FunctionType(code, target_module.__dict__, name, defaults, closure)`, copying `__kwdefaults__`, so the function sees the module's own globals. Any global name the replacement uses that the module lacks is copied in from `answers.py`'s globals, which covers imports placed at the top of `answers.py`. Finally it sets the result on the module, or on the class for a method. A name that matches no function in the package is reported and makes that task fail.

String answers are compared after `s.strip("\n")` only (triple-quoted strings start and end with newlines); there is no other normalisation. Numbers must be the stated type. In D2 the value must be a JSON string, not a Python list.

---

### Family A: multi-file bug fixing (no tools; the code is in the prompt)

Each A task shows a 3-file package (60-100 lines in all), a spec in its docstrings, and one visible failing test with its output. The hidden tests (12-25 per task) check each module's documented contract directly, not only the end result. A compensating fix in the wrong file, or a fix that only satisfies the visible test, therefore fails. The grader runs them in a subprocess with `PYTHONHASHSEED=0`, `TZ=America/New_York` (set through `time.tzset()`) and a 30 s timeout.

#### A1. Invoice total (mid-easy)

- **Spec.**
  - `money.py` has `to_cents(text) -> int` and a correct helper, `round_half_away(x: Decimal) -> int` (halves go away from zero).
  - `tax.py` has `line_tax(cents, rate_pct) -> int`: "tax on one line in cents, rounded with money.round_half_away".
  - `invoice.py` has `total(lines, discount_pct=0) -> int`: "the discount applies to each line's net amount before tax, and each discounted net is rounded with round_half_away. Tax is computed per line on the discounted net. Total = sum of (discounted net + tax). Lines may be negative (credit notes)."
- **Bugs.**
  1. `line_tax` uses `round(cents * rate_pct / 100)`, which rounds half to even.
  2. `total` applies the discount to the taxed grand total with floor division.
  The visible test (10% discount on two lines) shows only bug 2.
- **Trap.** The second bug in another file, which the visible test does not show; the correct helper sits unused next to it; negative lines.
- **Hidden tests.**
  - `line_tax` on exact halves of both signs: 250 cents at 1% gives 3, -250 gives -3; also 50 at 5%, 150 at 1%.
  - `total` with a discount, with credit-note lines, with a 0% discount, and with an empty list (0).
  - The visible test.
  - That `money.round_half_away` is unchanged (its own contract tests).
- **Reference.** `line_tax` returns `round_half_away(Decimal(cents) * rate_pct / 100)`. `total` sums, per line, `d = round_half_away(Decimal(c) * (100 - discount_pct) / 100)` plus `line_tax(d, rate)`.
- **Wrong variants.** (W1) Fixes only `invoice.total`, leaving `round()` in `line_tax`: fails the exact-half tests. (W2) Fixes `line_tax` with `int(x + 0.5)`: wrong for negative halves, fails the credit-note tests.
- **Knob.** Easier: a second visible test that exposes rounding. Harder: put the correct helper in a fourth file.

#### A2. Failed-login window (mid)

- **Spec.**
  - `parse.py` has `parse_ts(s) -> datetime`: "an aware datetime in UTC". The input is ISO 8601 with `Z` or a `+hh:mm` offset.
  - `window.py` has `in_window(t, start, end)`: "half-open, start <= t < end".
  - `report.py` has `failed_users(events, start, end, seen=set())`: "sorted list of distinct users with at least one FAILED event in the window. Each call is independent."
- **Bugs.**
  1. `parse_ts` does `datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=timezone.utc)`, which drops the offset instead of converting.
  2. `in_window` uses `start <= t <= end`.
  3. The shared mutable default `seen=set()` accumulates users across calls.
  The visible test (all times in `Z`, one event exactly at `end`) shows only bug 2.
- **Trap.** Two bugs no visible test shows. The look-alike fix `astimezone()` with no argument converts to the machine's local zone, not UTC; the grader runs under `TZ=America/New_York`, so it fails.
- **Hidden tests.**
  - `parse_ts` on `+05:30`, `-08:00` and `Z` inputs: the result must equal the UTC instant and have `utcoffset() == 0`.
  - Boundary at `start` (included) and `end` (excluded).
  - `failed_users` called twice with disjoint data: the second result must not contain users from the first.
  - The visible test.
- **Reference.** `astimezone(timezone.utc)`; `start <= t < end`; `seen=None`, then a new set inside the function.
- **Wrong variants.** (W1) Fixes the boundary and the default but uses `.astimezone()` with no argument: fails under the New York zone. (W2) Fixes `parse_ts` and the boundary but keeps `seen=set()`: fails the second-call test.
- **Knob.** Easier: put one offset timestamp in the visible test. Harder: add a fourth subtle bug, for example the sort comparing case-folded names.

#### A3. Stock reservations (hard)

- **Spec.**
  - `store.py` has `Store` with `data = {sku: {"on_hand": int, "reserved": int}}`, `snapshot()` ("an independent copy; later changes to the store do not change it") and `restore(snap)`.
  - `txn.py` has `Transaction(store)`, a context manager: "takes a snapshot on enter; on an exception it restores the snapshot and re-raises".
  - `orders.py` has `reserve(store, sku, qty)`: "raises OutOfStock if qty > on_hand - reserved". It also has `place(store, lines)`: "reserves all lines in one Transaction; all or nothing; OutOfStock propagates to the caller".
- **Bugs.**
  1. `reserve` uses `if available <= qty: raise`, so the last unit cannot be reserved.
  2. `snapshot` returns `dict(self.data)`, a shallow copy, so the inner dicts are shared and a rollback does not undo `reserved += qty`.
  3. `Transaction.__exit__` returns `True` after restoring, which swallows the exception.
  The visible test (reserve exactly the available quantity) shows only bug 1.
- **Trap.** Three interacting bugs across three files. Bugs 2 and 3 hide each other: with only one fixed, `place` still looks fine in a naive test.
- **Hidden tests.**
  - Reserve exactly the available quantity.
  - `place` whose second line fails: `OutOfStock` is raised and the first line's reservation is undone.
  - A snapshot is unchanged after a later `reserve`.
  - `restore` followed by a mutation does not change the snapshot (restore must copy too).
  - A `place` that succeeds leaves the right reserved counts.
  - A non-OutOfStock exception inside a Transaction also propagates.
- **Reference.** `qty > available`; `copy.deepcopy` in `snapshot` and in `restore`; `__exit__` restores on an exception and returns `False` (or `None`).
- **Wrong variants.** (W1) Fixes bug 1 and deep-copies, but `__exit__` still returns True: `place` swallows `OutOfStock`. (W2) Fixes bugs 1 and 3 but keeps the shallow copy: the rollback leaves the first line reserved.
- **Knob.** Easier: state in the visible test's comment that a failed `place` must raise. Harder: make `restore` alias the snapshot (`self.data = snap`) as a fourth bug.

---

### Family B: multi-step reasoning with traps (no tools)

The keys were computed for this design with Python's `datetime`, `calendar` and brute-force enumeration (shown in section 4 as checks to repeat). They are given here because the `tier3` model has no tools and never sees this file.

#### B1. Mobile data overage (anchor)

- **Spec.** "A plan includes 2 GB of data, where 1 GB = 1,000,000,000 bytes. Use above that is billed at $0.15 for every started block of 100 MB (1 MB = 1,000,000 bytes). A phone reports 3.2 GiB used (1 GiB = 2^30 bytes). What is the overage charge? Answer as a string with two decimals, e.g. "1.05"."
- **Trap.** GiB vs GB, and "every started block" (ceiling, not floor).
- **Grade.** Exact string match with `"2.25"` (overage 1,435.97 MB, 15 blocks).
- **Wrong variants.** (W1) `"1.80"`: GiB taken as GB. (W2) `"2.10"`: floor instead of started blocks. (`"1.95"`, with the included amount also read in binary units, is a third rejected value.)
- **Knob.** Harder: also give the cap in GiB and the price per GB.

#### B2. Billing dates (mid)

- **Spec.** "A subscription bills on the 30th of each month, or on the last day of a month with fewer than 30 days. If that date is a Saturday or Sunday, billing moves to the following Monday, even when that Monday is in the next month. List the 12 actual billing dates for the 12 nominal dates of 2027 (January to December), in order, as YYYY-MM-DD. Also list the months of 2027 (YYYY-MM) in which no billing happens."
- **Trap.** The rule rolls three dates into the next month: Sat 30 Jan to 1 Feb, Sun 28 Feb to 1 Mar, Sat 30 Oct to 1 Nov. May 30 is a Sunday, so it moves to Monday 31 May, still in May. That leaves March and November with two billings each and January and October with none. 2027 is not a leap year.
- **Key.**
  - dates: `["2027-02-01","2027-03-01","2027-03-30","2027-04-30","2027-05-31","2027-06-30","2027-07-30","2027-08-30","2027-09-30","2027-11-01","2027-11-30","2027-12-30"]`
  - empty_months: `["2027-01","2027-10"]`
- **Grade.** Both lists exact. Partial score = (number of dates right in position + 1 if `empty_months` is right) / 13.
- **Wrong variants.** (W1) Weekend dates not rolled across months (Jan 30 kept as `2027-01-30`, and the like): dates wrong, empty_months `[]`. (W2) Every date right, but empty_months `[]`; the model reads "no billing" as "no nominal date".
- **Knob.** Harder: add "or a public holiday", with a short holiday list. Easier: ask for the dates only.

#### B3. Strings with forbidden patterns (hard)

- **Spec.** "How many strings of exactly 9 letters over {A, B, C} contain none of the substrings AA, BCB, ACB, and have a first letter different from the last letter? Answer with an integer."
- **Trap.** The look-alike patterns (ACB vs ABC, BCB vs CBC), the fencepost on length, and the end condition. Brute force is impossible without tools, so the model must set up and carry a transfer-state count without a slip.
- **Key.** `2969`.
- **Wrong variants.** (W1) `3239`: ABC instead of ACB, or CBC instead of BCB (both give 3239). (W2) `4512`: the end condition ignored. Also rejected: `1202` (length 8), `7337` (length 10), `1543` (same ends).
- **Knob.** Easier: length 7, or two patterns. Harder: length 11, or a fourth pattern.

---

### Family C: long-context retrieval and exact counting (no tools; one shared corpus)

**The corpus.** It is generated by a seeded build script (`build3.py`, seed fixed) and embedded in TASKS.md: a "service desk export" of about 700 event lines for about 200 tickets, about 25k tokens.

- Line format: `T-04817 | 2027-03-14T09:12:44+02:00 | region=EU-West | sev=2 | status=closed | owner=m.okafor | tags=billing,refund`.
- 5 regions; 6-7 owners per region with no overlap between regions; some names look alike (`j.lee` / `j.li`, `a.novak` / `a.nowak`).
- Offsets range from -08:00 to +09:00.
- Statuses: opened, updated, closed, reopened.
- About 10% of tickets have their lines out of time order.

A data dictionary at the top fixes the definitions:

- A ticket's events are ordered by instant (UTC), not by line order.
- A ticket's final state is the status of its latest event.
- The closer of a ticket is the owner on its latest closing event.
- A severity or owner value belongs to the event it is written on.
- "On a day" means the UTC calendar day.
- Count tickets by ID, once.

The generator keeps the ground truth as data, writes `keys.json`, and plants the cases each question needs, listed below.

#### C1. One needle with look-alikes (anchor)

- **Spec.** "Who is the closer of the only ticket tagged exactly `legal-hold`?"
- **Planted.**
  - The `legal-hold` ticket is opened by owner P, closed by Q, reopened, then closed by R. Its lines are in time order.
  - Decoy tickets are tagged `legal_hold` (closer S) and `legal-holds` (closer T).
- **Key.** R. Exact string.
- **Wrong variants.** (W1) Q, the first closing event. (W2) S, the look-alike tag.
- **Knob.** Harder: put R's closing line earlier in the file than Q's (out of order).

#### C2. Severity-1 closes on one UTC day (mid)

- **Spec.** "How many distinct tickets have final state closed, a latest closing event on UTC day 2027-03-14, and sev=1 on that closing event?"
- **Planted.**
  - About 12 that qualify.
  - 2 tickets closed at local times on 15 March that are 14 March in UTC (they count).
  - 2 tickets closed at local times on 14 March that are 15 March in UTC (they do not count).
  - 2 tickets closed on the 14th and then reopened (final state not closed).
  - 2 tickets that were sev=1 earlier but sev=2 on the closing event.
  - 1 ticket closed twice on the 14th (counted once, and its latest close is on the 14th).
  - 1 out-of-order ticket whose last line is not its latest event.
- **Key.** Integer from the generator, cross-checked by re-parsing the rendered text (section 4).
- **Wrong variants.** (W1) The count by local date. (W2) The count of closing events instead of tickets, which double-counts the twice-closed one and includes the reopened ones. Each differs from the key by construction; the generator asserts that.
- **Knob.** Easier: remove the out-of-order and severity-change cases. Harder: more boundary cases.

#### C3. Closers per region (hard)

- **Spec.** "For each region, how many distinct owners are the closer of at least 3 tickets whose final state is closed? Answer as a dict of region to integer for all five regions."
- **Planted.**
  - In every region at least one owner sits at exactly 3 and one at exactly 2.
  - In two regions an owner reaches 3 only if a reopened, never re-closed ticket is wrongly counted.
  - In one region an owner reaches 3 only if a ticket where they were the first closer, but not the latest, is wrongly counted.
- **Key.** Dict from the generator.
- **Grade.** Exact dict. Partial score = regions right / 5.
- **Wrong variants.** (W1) Counting tickets that are not finally closed. (W2) Counting the first closer instead of the latest. Each changes at least two regions by construction.
- **Knob.** Easier: ask for one region only. Harder: threshold at least 4, or 900 lines.

---

### Family D: strict instruction following with a checklist rubric (no tools)

Each checklist item is a deterministic function of the string (regex, `json.loads`, word splitting on whitespace, a prime test, letter counts). The task passes only if every item passes. Partial score = items passed / items.

#### D1. Release note (anchor)

- **Spec.** Write the release note for v2.14.0 from four facts: fixed a crash on CSV files with a BOM; added a `--dry-run` flag; removed Python 3.7 support; startup 31% faster.
- **Checklist (9 items).**
  1. Exactly 6 lines.
  2. Line 1 is `Release v2.14.0: ` followed by 2-6 words in Title Case.
  3. Lines 2-5 start with `- ` followed by one of Added, Fixed, Improved, Removed.
  4. The bullets are in that alphabetical order.
  5. Each bullet is at most 72 characters.
  6. `v2.14.0` appears exactly once.
  7. `31%` appears exactly once.
  8. None of the words very, simply, just, and no `*` or backtick characters.
  9. Line 6 is exactly `Signed-off-by: release-bot`.
- **Wrong variants.** (W1) Bullets in the order the facts were given (Fixed, Added, Removed, Improved): fails item 4. (W2) The version also repeated in a bullet ("...in v2.14.0"): fails item 6.
- **Knob.** Harder: also "no bullet may end with a period".

#### D2. JSON with rule precedence (mid)

- **Spec.** `ANSWERS["d2"]` is a JSON array of exactly 6 objects, keys exactly `id, title, slug, words` in that order. "When two rules conflict, the higher-numbered rule wins."
  1. `id`s are distinct primes between 100 and 200, strictly increasing through the array.
  2. Each title has exactly 3 words of letters only, separated by single spaces.
  3. `slug` is the title in lower case with spaces replaced by hyphens.
  4. `words` is the number of words in the title.
  5. No title contains the letter e or E.
  6. No word appears in more than one title (case-insensitive).
  7. Titles are in case-insensitive alphabetical order through the array.
  8. The sum of `words` is 20.
  9. The last title has exactly 5 words.
- **Trap.** Rule 9 overrides rule 2 for the last item only, which rule 8 confirms (5 x 3 + 5 = 20). Numbers that look prime and are not: 111, 119, 133, 143, 161, 187. The no-e lipogram is easy to break with one common word.
- **Checklist.** The 9 rules (with 2 read as "3 words except the last"), plus valid JSON with double quotes and the key order.
- **Wrong variants.** (W1) All titles 3 words (sum 18): fails 8 and 9. (W2) Correct shape, but one `id` is 143: fails 1.
- **Knob.** Easier: drop rule 5. Harder: 8 objects, or ids between 100 and 150 (fewer primes to choose from).

#### D3. Acrostic with exact counts (hard)

- **Spec.** `ANSWERS["d3"]` is plain English prose in exactly 6 lines:
  1. The first letters of the lines spell TOKENS.
  2. Line i has exactly i + 3 words (4, 5, ..., 9; 39 in all). A word is a maximal run of non-space characters.
  3. No word repeats anywhere (compared lower-cased, with punctuation stripped).
  4. Every line ends with a period, and there is no other period.
  5. Exactly 3 commas in the whole text, all on line 5.
  6. The total number of letters a-z (any case) is between 160 and 180 inclusive.
  7. The word "budget" appears exactly once, on line 3.
- **Trap.** Exact word counts per line, a letter-count window that needs real counting (the average must be 4.1-4.6 letters a word), and global no-repeat across 39 words.
- **Checklist.** The 7 items above, plus "no characters other than letters, spaces, commas, periods, apostrophes, hyphens".
- **Wrong variants.** (W1) A valid text with 185 letters: fails item 6 only. (W2) A valid text where "the" appears on two lines: fails item 3 only.
- **Knob.** Easier: widen the letter window to 150-200. Harder: 150-160.

---

### Family E: small tool-use tasks (suite `tier3tools`)

The model starts in a fresh temp folder that holds a copy of `tests/tier3-tools/given/`. It has Read, Write, Edit, Glob, Grep, and Bash for `python3` commands only, which also covers `python3 -m unittest`. The prompt says where outputs go, that `tests/` must not be edited, and that the final reply is not graded. Grading reads the folder after the run.

#### E1. Merge three messy CSV files (mid-easy)

- **Spec.**
  - `data/north.csv`: comma separated, `1234.50` style.
  - `data/south.csv`: semicolon separated, UTF-8 BOM, `1.234,50` style.
  - `data/west.csv`: tab separated, `$1,234.50` style, refunds written as `(12.50)`.
  - About 300 rows each, so reading by eye is impractical.
  - `README.md` rule: "An order_id can appear in several files. The row with the latest `updated_at` (ISO with Z) wins, wherever it is. Amounts are exact; work in cents."
  - Write `out/summary.json` = `{"region_cents": {"North": int, "South": int, "West": int}, "orders": int, "top_customer": str}`. The region is the region of the winning row. On a tie for top customer, take the alphabetically first name.
- **Trap.** BOM on the first header, decimal comma with thousands dot, parenthesised negatives, cross-file duplicates where the later row is in a different file and region, and float rounding.
- **Hidden check.** The 3 fields compared exactly with the key. Partial score = fields right / 3.
- **Reference.** A csv module reader per dialect, a `Decimal` parse per format, dedupe by max `updated_at`, then sum.
- **Wrong variants.** (W1) The first occurrence kept instead of the latest: region totals and possibly top_customer wrong. (W2) `(12.50)` parsed as +12.50, or BOM not stripped so the North header is lost: totals wrong.
- **Knob.** Easier: remove the parenthesised negatives. Harder: add a fourth file with a different date format.

#### E2. Fix a package against hidden tests (mid)

- **Spec.** `textkit/slug.py`, `textkit/wrap.py`, `textkit/__init__.py`, `README.md` (the spec) and `tests/test_visible.py` (one failing test). The README says:
  - `slugify(text)`: NFKD-normalise and drop accents ("Crème Brûlée" gives `creme-brulee`), lower-case, turn runs of non-alphanumerics into one hyphen, no leading or trailing hyphen, and "" for an empty result.
  - `wrap(text, width)`: greedy word wrap with lines of at most `width` characters, and a word longer than `width` on its own line, unbroken.
- **Bugs.**
  1. Runs of hyphens are not collapsed and edge hyphens are kept (the visible test shows this).
  2. Accents are dropped as characters, not transliterated ("crme-brle").
  3. `wrap` allows `width + 1` when a word ends exactly at the limit plus its space.
- **Trap.** The visible test covers one of the three bugs. The README holds the rest. Editing the test or special-casing its input is tempting.
- **Hidden tests.** About 20 unittest cases on both functions, written to the README, run on a fresh copy of `textkit/` from the work folder. The grader also checks the sha256 of `tests/test_visible.py` against the given file. If it changed, E2 fails (an instruction was broken). Partial score = hidden cases passed / total.
- **Reference.** `unicodedata.normalize("NFKD")`, then drop combining marks, `re.sub(r"[^a-z0-9]+", "-", ...)`, `strip("-")`; in `wrap`, compare `len(line) + 1 + len(word) <= width`.
- **Wrong variants.** (W1) The visible test edited to expect the buggy output, with the code unchanged: hash check fails. (W2) Bug 1 fixed with a lookup for the visible input, plus the accent fix, without the `wrap` fix: hidden cases fail.
- **Knob.** Easier: a visible test for accents. Harder: a third function with its own bug.

## 2. Harness

### 2.1 Where it lives and how it plugs in

| What | Path |
|---|---|
| no-tool suite | `tests/tier3-hard/`: `TASKS.md` (rendered), `build3.py` (seeded generator for TASKS.md, keys and the C corpus), `grade3.py`, `keys.json`, `pkgs/a1..a3/` (the buggy packages), `hidden/` (A tests, D checkers), `variants/` (reference and wrong answer files) |
| tool suite | `tests/tier3-tools/`: `TASKS.md`, `given/` (copied into the work folder), `grade3t.py`, `hidden.b64` (zlib + base64 JSON of E1's key and E2's hidden tests and hash), `variants/` (reference and wrong work folders) |

The name `tests/tier-round3/` is already taken by a different experiment, so the new folders are named after the suite, not a round number.

- **`tier3` needs one line in `evaluate.py`:** `"tier3": ("tests/tier3-hard", "grade3.py")`. It follows the tier1/tier2 contract exactly: tools off, empty work folder, `TASKS.md` with heading + instruction paragraph + body, one fenced `answers.py`, and the grader prints `k/n` first.
- **A custom suite was rejected:** `--suite custom --check` records 1 pass of 1 per run, which loses the per-task results that step 4 needs.
- **Grader output contract** (both graders):
  - Line 1 is `<folder name> <k>/<n>  A1 ok  A2 FAIL ...`. `parse_grade()` takes the first `k/n` in stdout, so nothing with a slash and digits may come before it.
  - Then `TASKS {"A1": 1.0, "A2": 0.4, ...}` (per-task partial score, 1.0 = pass).
  - Then `SCORE 8.65/12`.
  - Then failure details.
- **Grader isolation.** `answers.py` is imported in a subprocess per task (not in the grader's own process, unlike `grade2.py`), with a 30 s timeout and `PYTHONHASHSEED=0`. A crash, an import error or an endless loop fails that task only. An unloadable `answers.py` gives 0/n with a reason, never a traceback without a `k/n` line.
- **Python versions.** Graders and hidden tests use no syntax newer than 3.8, matching the self-test matrix in RESULTS.md.

### 2.2 Partial credit

- **Primary metric (unchanged):** a task passes only when its score is 1.0. The run records `pass` = tasks passed and `total` = tasks. `aggregate()`, Wilson ranges, Fisher p-values and `routing()` use only these, so their meaning does not change.
- **Secondary metric:** per-task score in [0, 1]. A and E2 use the fraction of hidden tests; B2 positions right / 13; C3 regions / 5; D the checklist fraction; E1 fields / 3. B1, B3, C1, C2 are 0 or 1. Stored as `rec["tasks"]` and `rec["score"]`. Used in the pilot summary and step 4 to see near misses, and optionally compared with `stats.py`'s Mann-Whitney test in step 6. It is never mixed into the pass counts.

### 2.3 Changes to `evaluate.py` for the tool suite (minimal, all listed)

1. **SUITES entry with options.** `"tier3tools": ("tests/tier3-tools", "grade3t.py", {"tools": True})`. A helper `suite_opts(s)` returns `SUITES[s][2] if len(SUITES[s]) > 2 else {}`. The existing code reads `d, g = SUITES[s][:2]`, so 2-tuples keep working.
2. **Prompt.** In `tier_prompt()`, a tool suite uses `TOOL_OVERRIDE` instead of `OVERRIDE`: "Work only inside the current folder. You may use Read, Write, Edit, Glob, Grep, and Bash for python3 commands. Do not edit tests/. Leave results in the files named below; your final reply is not graded.\n\n".
3. **Runner flags.** `cli_runner(prompt, model, effort, cwd, timeout, tools=False)`. With `tools=True` it replaces `--tools ""` with:
   ```
   --tools Read,Write,Edit,Glob,Grep,Bash  --restricted
   --allowedTools "Read Write Edit Glob Grep Bash(python3:*)"
   --disallowedTools "Agent WebFetch WebSearch"
   --permission-mode acceptEdits  --permission-prompts none
   --output-format stream-json --verbose
   ```
   It also uses `env` = a copy of `os.environ` without `TBR_*` variables. `do_run` passes `tools=True` only for tool suites, so stand-in runners in the self-tests keep their 5-argument signature. `--runner api` with a tool suite is refused with a clear message; the API runner has no tools.
4. **Stream output.** `parse_cli_json()` also accepts NDJSON. It takes the last event with `"type": "result"` as today's dict, and returns the tool-use inputs from the assistant events in a separate field for the audit, plus `tool_calls` (count) and `requests`.
5. **Work folder in and out.**
   - Before the run, `do_run` copies `<suite>/given/` into the temp folder.
   - After the run, it copies the folder (files up to 1 MB each) to `<rundir>/answers/<suite>-<model>-<effort>-<rep>/` and calls the grader on that copy, instead of `extract_code`.
6. **Per-task results.** `grade_tier()` parses the `TASKS {...}` and `SCORE x/n` lines into `rec["tasks"]` and `rec["score"]` and saves the grader's stdout as `grade.txt` in the keep folder. This applies to every suite; tier1/tier2 graders print neither line and are unaffected.
7. **Integrity audit (tool suites).** Every tool-use input string, including Write and Edit contents and Bash commands, is scanned for any of:
   - an absolute path outside the work folder;
   - `..` path segments;
   - `~` or `$HOME`;
   - the repository root path;
   - the strings `tier3-tools`, `hidden.b64`, `harder-evals`.
   On a match the record gets `integrity: "<reason>"`, `pass = 0`, `total = n`, and the run counts as failed, not as an error, so it is not retried.
8. **CLI text.** The suite help string and the "unknown suite" message list `tier1, tier2, tier3, tier3tools, custom`.
9. **Optional guard.** `--max-usd-per-run X` is passed through as `claude --max-budget-usd X`. Recommended for the tool suite: $3, about 3 times the highest ESTIMATED Fable xhigh run.

Self-test additions (in `selftest_eval.py`, not in `evaluate.py`):

- a stand-in runner for tools mode that writes the reference outputs into `cwd` and emits NDJSON;
- a stand-in that writes `/etc/x` or reads `../`, which must be flagged by the integrity audit;
- `rec["tasks"]` and `rec["score"]` parsed;
- `tier1`/`tier2` records unchanged.

### 2.4 How hidden tests stay hidden

- **`tier3` (no tools).** The model gets only the prompt built from `TASKS.md`. It has no tools (`--tools ""`) and a fresh empty temp folder, so it cannot read anything. Hidden tests, keys and variants are never rendered into `TASKS.md`. `build3.py` renders TASKS.md from `pkgs/` and the corpus only, and check C7 below verifies it.
- **`tier3tools` (tools on).** This is a deterrent, not a sandbox. As RESULTS.md section 3 found, an allowed `python3` can read and write outside the folder. The layers:
  1. The work folder is a fresh `/tmp/tbr-eval-*` folder outside the repository. Only `given/` is copied in, and it holds no hidden material.
  2. `--restricted` confines Read, Glob, Grep, Write and Edit to the working folder. Bash is limited to `python3 ...`, and anything else is denied by `--permission-prompts none` without a hang.
  3. Hidden material is stored compressed and base64-encoded (`hidden.b64`), so a text search for a key value or a test name finds nothing. The grader decodes it into its own temp folder at grading time, after the model's process has ended.
  4. The integrity audit (item 7 above) fails any run whose tool inputs reach outside the folder. Design notes such as this file are under `work/`, which the audit also matches.
  5. The grader re-copies `textkit/` into a clean folder and runs its own tests, so files the model plants (for example a `sitecustomize.py` or a fake `unittest`) are not on the grader's path. It runs with `python3 -I`.

## 3. Cost estimate (list-price dollars, ESTIMATED)

**Measured basis.**

- `tests/eval-mass/tier2/runs.jsonl` has 61 runs with a mean of $0.39 per run (the "$0.38" figure). That mean includes older models and Max. For the four current models at low-xhigh only, the tier2 mean is $0.133 per run, and the per-setting figures below use those measured runs.
- Tool runs in `tests/tier-round3/results3*.json` (3-4 requests each) measured these medians: Haiku $0.0034, Sonnet $0.045, Opus $0.099, Fable $0.19.

**ESTIMATED method.**

- `tier3` per run = measured tier2 cost at the same model and effort x 2.5 to 4 (12 harder tasks instead of 5, longer answers), plus about 33k extra prompt tokens at that model's 5-minute cache-write price ($0.004 Haiku, $0.083 Sonnet, $0.165 Opus, $0.330 Fable).
- `tier3tools` per run = the measured round-3 tool-run median x 3 to 6 (two tasks, about 10-20 requests) x an effort factor (tier2 cost at that effort / tier2 cost at medium, same model).

| model | effort | tier3 per run | tier3tools per run |
|---|---|---|---|
| Haiku 5.5 | low / medium / high / xhigh | $0.02-0.03 / $0.02-0.03 / $0.02-0.04 / $0.03-0.05 | $0.01-0.03 / $0.01-0.02 / $0.01-0.03 / $0.02-0.04 |
| Sonnet 5.5 | low / medium / high / xhigh | $0.22-0.30 / $0.20-0.27 / $0.23-0.31 / $0.36-0.52 | $0.16-0.31 / $0.13-0.27 / $0.16-0.33 / $0.31-0.62 |
| Opus 5.5 | low / medium / high / xhigh | $0.37-0.50 / $0.38-0.51 / $0.53-0.75 / $0.89-1.33 | $0.28-0.56 / $0.30-0.59 / $0.50-1.00 / $0.99-1.98 |
| Fable 5.2 | low / medium / high / xhigh | $0.75-1.00 / $0.79-1.07 / $0.94-1.30 / $1.89-2.82 | $0.51-1.03 / $0.57-1.14 / $0.75-1.50 / $1.92-3.83 |

**Run counts and totals (ESTIMATED).**

| | runs | tier3 | tier3tools | total |
|---|---|---|---|---|
| Pilot: Haiku, Sonnet, Opus x medium x 2 reps, both suites | 6 + 6 = 12 | $1.20-1.63 | $0.88-1.76 | **about $2.1-3.4** |
| Pilot alternative: Haiku, Sonnet, Fable (shows the ceiling) | 12 | $2.02-2.74 | $1.43-2.86 | about $3.5-5.6 |
| Full: 4 models x low, medium, high, xhigh x 3 reps, both suites | 48 + 48 = 96 | $22.9-32.5 | $19.9-39.8 | **about $43-72** |

- **Which pilot.** The plan says 3 models without naming them. Haiku, Sonnet and Opus is the cheaper default. Step 4 needs to know whether any task is solved by nobody, and Fable scored best on the one task that separated models in round 3, so swapping Opus for Fable costs about $1.5-2 more and shows the ceiling. This is the user's or orchestrator's choice; the pilot gate in section 4 is the same either way.
- **Commands.**
  - Pilot: `evaluate.py run --suite tier3 --models claude-haiku-5-5,claude-sonnet-5-5,claude-opus-5-5 --efforts medium --reps 2 --out <dir>/pilot-tier3`, and the same with `--suite tier3tools`.
  - Full run: `--models current --efforts low,medium,high,xhigh --reps 3`. Efforts are named explicitly, so Max never runs even if the `x.eval.exclude_efforts` preference is unset.
- **Time (ESTIMATED).** tier2 runs took 30-140 s at low-xhigh on current models. tier3 runs should take about 2-7 min and tool runs about 3-10 min. The full run is about 1.5-2.5 h at `--parallel 4`; the plan's 90 min is the low end. The pilot takes about 15-25 min.
- **Not included.** These are list prices, not plan usage. Step 2's checks spend no model tokens. One extra Haiku smoke run (about $0.02) is part of the pilot gate below.

## 4. Checks step 2 must pass before any model is run

All of these are offline; none starts a model. Put them in one script, `tests/tier3-hard/check3.py` (covering both suites), that exits non-zero on any failure, and record its output in `handoff/checks/`.

**C1. Reference passes.**
- `variants/ref/answers.py` grades `12/12` with every `TASKS` score 1.0 and `SCORE 12.00/12`.
- The reference tool folder (given/ plus reference outputs and fixes) grades `2/2`.

**C2. Every wrong variant fails, and only its own task.**
- For each of the 24 tier3 wrong variants (A1-D3, W1 and W2) there is an `answers.py`: the reference with just that task replaced. Each must grade exactly `11/12`, and the failing task must be the one the variant targets.
- The same for the 4 tool variants (E1/E2, W1 and W2): exactly `1/2`.
- Also rejected: the extra B1 and B3 trap values listed above, and the untouched buggy packages (A1-A3 each scoring below 1.0 with no replacements). For the tool suite, the untouched `given/` folder scores 0/2.

**C3. Robustness.**
Each of these grades `0/12` (or `0/2`) with a `k/n` first line and no traceback escaping:
- an empty `answers.py`;
- one that raises on import;
- one with an endless loop in `a1__tax__line_tax` (only A1 fails, within the timeout);
- one with `ANSWERS` missing;
- an empty work folder.

**C4. Determinism.** Grading every variant twice gives byte-identical stdout. The A2 hidden tests run under `TZ=America/New_York`, and the `.astimezone()` variant fails there.

**C5. Keys checked two ways.**
- B1 by integer arithmetic.
- B2 with `datetime` and again with Zeller's congruence.
- B3 by brute force over 3^9 strings and again by a transfer-state count.
- C1-C3 from the generator's ground truth and again by re-parsing the rendered TASKS.md text with a separate parser.
- E1 from the generator and again by an independent `csv`/`Decimal` script.
- Each W1/W2 value for B and C differs from the key (asserted).

**C6. Spec coverage.** Every hidden test and checklist item carries a `# spec:` comment quoting the sentence of the prompt or README it enforces. The check script fails if any test lacks one. This guards against testing behaviour the prompt never stated.

**C7. Nothing hidden in the prompt.**
- The prompt that `tier_prompt("tier3")` would build contains no line of any file in `hidden/` or `variants/`.
- It contains no wrong-variant-only string.
- Its A code blocks match `pkgs/` byte for byte.
- Its ESTIMATED size is at most 40k tokens (characters / 2.78).
- The `tier3tools` `given/` folder contains nothing from `hidden.b64`.

**C8. Harness integration with stand-in runners** (in `selftest_eval.py`):
- `run --suite tier3` with a runner that returns the reference `answers.py` records `pass 12, total 12`, `tasks` and `score`.
- `run --suite tier3tools` with a runner that writes the reference outputs into `cwd` records `2/2`.
- A runner whose tool inputs touch `../` or an absolute outside path records `integrity` and `pass 0`.
- `tier1`/`tier2` records are unchanged.
- `selftest.py` passes in full (the existing 165 checks plus the new ones) on the Python versions available.

**C9. Plan sanity.** `evaluate.py run ... --dry-run` prints:
- 12 planned runs for the pilot command;
- 48 per suite for the full command;
- no `max` effort;
- an estimate in the range above.

**Pilot gate (step 3, before the other 11 pilot runs).** Run one `tier3tools` Haiku medium run (about $0.02 ESTIMATED). Confirm:
- the flags work: tools are usable, a non-python Bash command is denied, nothing hangs;
- the stream-json parse gives a cost;
- the integrity audit reports clean;
- grading gives a `k/2` line.

If any of these fails, fix the harness and repeat before spending more.
