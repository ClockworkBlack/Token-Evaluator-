# Tool suite, hardest jump (T3): E1-E4 replaced

Why: after one tuning pass Haiku 5.5 low solved 16/16 and Sonnet medium 8/8 task results (MEASURED, pilot). Old tasks
were fully written specs, which both follow well. New tasks need discovery (facts only in the files), interacting
bugs, exact tie rules and a speed limit. Source: `tests/tier3-tools/src3t/`. Rates ESTIMATED (no model run); solved = all checks pass.

## E1. Reverse-engineer RCF v2 (binary codec, decode + encode, exact round trip)
- Given: README (4 rules), `FORMAT.md` written for v1 and out of date, 11 sample `.rcf` + `.json` pairs, 4 bad files.
- Must discover from bytes: per-record length prefix; key table shared across records (even varint = new key of
  that many UTF-8 bytes, odd = back-reference); short strings 0x80|len up to 31 *bytes* (not chars); 0x44 packed
  int lists (count >= 2, zigzag first value + zigzag deltas, bools excluded); zigzag for 0x40 ints; big-endian
  float; CRC-32 over the whole file before it, big-endian (v1 notes say: record bytes, little-endian).
- Traps: `isinstance(True, int)`; `decode(b) == json` passes with 1 == 1.0 == True (the grader compares types);
  rule 3 (reject anything the writer would not write: non-minimal varints, long form for short strings, unpacked
  int lists, repeated inline keys, duplicate keys) is easiest as "re-encode and compare", which few will think of;
  ValueError only (truncation gives IndexError/struct.error otherwise).
- Fairness: rule 1 says the samples show every choice and boundary; selfcheck proves every encoding feature of the
  hidden values (31/32-byte strings, 63/64, -1, 1-item int list, int+bool list, utf-8 lengths, value equal to a key)
  occurs in the samples. 47 hidden cases (encode bytes, decode values, 22 invalid inputs).
- Haiku-low fails: rarely gets all six undocumented features plus canonical rejection. Haiku-low 5-15%,
  Sonnet-medium 25-45%, top model 60-80%.

## E2. paykit: 13 modules, six bugs, visible test points at the report
- One visible failure (`test_report_layout`, wrong pay totals). Cause: late-binding lambda in `rates.py` (every kind
  uses the last multiplier). The other five pass every visible test: `dict(template)` shallow copy of a default
  argument shares `flags` across workers and calls (`ledger.py`); `round(float(x), 2)` (2.675 -> 2.67, 0.125 -> 0.12)
  in `money.py`; `replace(tzinfo=)` instead of `astimezone` in `clock.local_day`; `sort(reverse=True)` on
  (pay, name) reverses name ties (`rank.py`); `lower()` without NFC (`Straße`/`STRASSE`, composed vs decomposed
  `ë`) in `names.py`. Bugs interact: name merging changes overtime splits and flags.
- Each bug left alone fails E2 (selfcheck, MEASURED); fixing only the visible bug scores 0.53 (19/36 cases, MEASURED).
- Haiku-low fails: fixes the visible bug and stops, or finds 2-3 of 6. Haiku-low 5-15%, Sonnet-medium 25-50%, top 60-85%.

## E3. Job scheduler simulation (prose spec, tie rules, speed)
- Exact event list with: urgency = priority*age_step + waiting time (ties: lower index), retries resetting the
  ready time, transitive cancellation emitted after completions in index order, duplicate deps counted once,
  ready time max(submit, last dep), deps on future submits, cycle/unknown/duplicate validation.
- 26 small cases + 3 large ones (120k-200k jobs, >100k waiting, 100k-long dependency chain, times to 1e12), 10 s
  per call (reference 1.2-2.5 s MEASURED here). Must discover that urgency order is static (t cancels), so one
  heap works; naive max-scan times out on 2 large cases (e3w1, MEASURED); a recursive DFS cycle check hits
  RecursionError on the chain (MEASURED, score 0.97 = fail).
- Haiku-low fails: tie/retry details or O(n^2) scan. Haiku-low 0-15%, Sonnet-medium 20-45%, top 55-80%.

## E4. Meter exports with principled anomalies (rules.md + 6 files, ~1,570 lines)
- Principle: quarantine per `rules.md` (R1-R7, first broken rule wins); outputs: quarantine map + summary.
- Anomalies to find (none listed in the README): name order puts `export-10` before `export-9` (decides which
  overlap copy is R6); BOM (export-10), CRLF (export-12), no final newline + truncated line (export-13); unit lines
  vs a look-alike comment `# unit=Wh (collector note)`; data before the first unit line; mid-file kWh -> Wh switch;
  kWh with 4 decimals (whole vs not whole Wh); quoted id (csv module strips quotes: wrong), U+2011 hyphen, `DEV-O6`;
  Arabic-Indic digits (`\d` matches them); lowercase `z`, `+0000`, `.000Z`, `24:00:00`, Feb 30, NBSP, exponent;
  clock skew (+90 s pushes DEV-05's first reading before active_from, and pulls a "future" line back in time);
  local times at device offsets; conflicts vs equal duplicates across units; R7 against the last *accepted* line.
- Graded on 4 exact fields (quarantine map, accepted, by_rule, devices). Key: 221 quarantined, 1,325 accepted
  (MEASURED); generator plan and rule engine agree line by line (two-way check).
- Haiku-low fails: misses several of ~20 anomaly kinds. Haiku-low 0-10%, Sonnet-medium 15-35%, top 50-75%.

## Overall (ESTIMATED)
Haiku-low 0-15% per task (about 0.3 of 4 per run); Sonnet-medium 20-45% (about 1.3 of 4); a top model about 2.5-3 of 4.
If the pilot shows a task at 0% for every model, the easiest knob per task: E1 add a short paragraph on the key
table; E2 add a visible test for the money rounding; E3 drop the 200k chain case; E4 list the anomaly kinds.
