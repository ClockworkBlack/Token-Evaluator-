# TIER3-HARD: second tuning pass (builder T4)

Starting point (MEASURED earlier, no tools, one answers.py): Haiku 5.5 low 41/48 task results, Sonnet medium 23/24.
Goal: Haiku-low 0-35% on A1-A3, B2, B3, C2, C3, D2, D3; Sonnet-medium 20-60%; anchors B1, C1, D1 unchanged (Haiku >= 75%).
Every solve rate below is ESTIMATED (no model was run). Prompt size MEASURED by check3 C7: 108,521 chars = 39,036 tokens at 2.78 chars/token (limit 40,000; was ~36k).
Checks: `python3 tests/tier3-hard/check3.py --no-write` gives 0 FAIL on the tier3 half (C0-C7, C10, C11; 86 wrong variants each fail exactly their own task; patch-equivalence on 52 comparisons).
Tool-half FAILs seen (C1, C2, C5 build3t selfcheck, C8 selftest_eval "REAL tier3tools reference 4/4") belong to the other builder's work in progress; re-run later.

## Family A (README contract; 11 / 8 / 10 replaced functions; visible test still shows one symptom)
Each package got more README contract text and 3-4 new functions, each with a trap only the README states. Hidden cases: A1 105, A2 68, A3 80 (every spec quote occurs in the prompt).
- A1 invoice (11 fixes, 17 wrong variants): to_cents exact for any digit count (default Decimal context rounds at 28 digits); round_half_away for any-size Decimal (quantize raises); rate_for strip + lower; line_tax half away; discounted_net credit exemption; total per line; round_total (new: float/banker's trap, negative halves, step validation, 10**20); rate_key; by_rate per-line tax; top_rate (new: tie goes to the numerically larger rate, "9" vs "10" text trap); csv (new: no commas). Cross-module trap: fixing csv by removing commas inside money.format_cents breaks render/describe/format (variant a1w13).
- A2 failed-login windows (8 fixes, 16 wrong variants): naive ts means UTC (the obvious `astimezone(utc)` reads it as local EST5); parse_line empty fields; in_window half-open; overlaps empty windows; merge (sort, touching, empty, must not change the caller's list); bucket (new: minutes since 00:00 UTC, sizes 45/90/1000, offsets, validation); bursts (new: sort by instant not by ts text, exact gap continues); failed_users (shared default set, code-point sort).
- A3 stock (10 fixes, 16 wrong variants): Store validation, add_stock validation, snapshot copy, reserve last unit, release validation, __exit__ must not swallow, nested transactions, shortfalls unknown sku, transfer (new: check order qty/src/dst/stock, no partial change), spread (new: remainder first, validation), reserved_percent (new: halves up in integers, on_hand 0).
Estimated solve (all cases must pass, 8+ independent traps each): Haiku-low 10-25%, Sonnet-medium 30-50% per package.

## Family B
- B2 (new default; the previous harder version stays as knob b2easy): 2028 (leap year), 14 holidays (two on weekends, Feb 29 and Mar 1 chained, 2029 spill), billing moves to the next business day, due date = 10th business day after, plus the number of business days in 2028 (250). 26 graded items; pass needs all. Two-way key (datetime vs Zeller with own month arithmetic). Wrong: holidays ignored, day 0 counted, Feb 28, weekend holidays subtracted, empty_months omitted. Estimated: Haiku 3-10%, Sonnet 25-45%.
- B3: 11 letters, five forbidden substrings (AA, BCB, ACB, CAC, CCC; overlaps allowed), first letter differs from last: key 6416 (brute force and transfer-state DP agree). Wrong: length 10/12, no end rule, one pattern dropped, first equals last. Estimated: Haiku 0-5%, Sonnet 15-35%.
- B1 anchor unchanged.

## Family C (corpus 820 lines, 227 tickets; was 797 / 216)
- New join: a list of 21 merged duplicates (`T-A -> T-B`); a duplicate is ignored in every question. Planted: 6 sev-1 closes on the 14th that are duplicates (C2), one duplicate third close per region for an owner with two real closes (C3), 10 noise duplicates. New mistake `keepdup` joins the subset assertion (all 128 C2 and 32 C3 subsets of mistakes change the answer); the independent re-parse of the rendered text applies the links. Wrong values w4 added.
- Not done: a 1200-line corpus (would exceed 40k tokens) and owner transfers (would break the one-region-per-owner rule that C3 and its key rely on).
- C2 (28 ids): Haiku 0-20%, Sonnet 25-50%. C3 (floor task, FLOOR_TASKS unchanged): Haiku 0%, Sonnet 10-35%. C1 anchor unchanged (only the extra definition and list add reading).

## Family D
- D2 (new default; old one stays as knob d2easy): 10 objects; ids prime with prime digit sum in 100-200, consecutive gap >= 6 (6 id sets fit); titles without a or e; unique words; alphabetical; first word of title k has 3 + (k mod 3) letters; sum 32; last title 5 words (rule 11 beats rule 3). Grader accepts any valid answer. Estimated Haiku 5-20%, Sonnet 35-60%.
- D3: letter window 150-155 (was 150-160); new rules: first word of line i has i+1 letters, six different last letters, exactly five 2-letter words, on top of acrostic, word counts, no repeats, commas, budget, rising last-word lengths. Wrong variants W1-W5 each fail one rule only (asserted). Estimated Haiku 0-10%, Sonnet 20-45%.
- D1 anchor unchanged.

## Files changed
tests/tier3-hard: bcd.py, build3.py (A edit tables, 49 A wrong variants), hidden/a_cases.py, hidden/a_child.py (scenarios callmut, a3_meth, a3_nested), pkgs/a1-a3, regenerated TASKS.md, keys.json, variants/. check3.py and grade3.py unchanged.
