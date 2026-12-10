# paykit

Pay for shift work. Standard library only. Everything below is importable from `paykit` (`from paykit import payroll, ...`). Functions never modify their arguments. Bad input raises `ValueError` (and no other exception type).

## Data

- A *shift* is a dict with `"worker"` (a name, str), `"start"` and `"end"` (date-times written `YYYY-MM-DDTHH:MM:SS+HH:MM` or `YYYY-MM-DDTHH:MM:SS-HH:MM`; `end` is after `start`), and `"kind"`: one of `"regular"`, `"night"`, `"weekend"`, `"holiday"`.
- A *config* is a dict with `"base_rate"` (a decimal amount per hour, as a str such as `"18.40"`), `"multipliers"` (a dict from each of the four kinds to a decimal str), `"site_offset"` (`+HH:MM` or `-HH:MM`), `"overtime_after"` (an int, in hours) and `"overtime_multiplier"` (a decimal str).

All money arithmetic is exact decimal arithmetic, never binary floating point. *Rounded to cents* means rounded to two decimals with halves rounded away from zero (0.125 becomes 0.13, 2.675 becomes 2.68). Amounts are returned as strings with exactly two decimals, such as `"12.50"`.

## normalize_name(name)

Normalise `name` with Unicode NFC, then apply `str.casefold()`, then replace every run of whitespace (as `str.split()` sees it) with one space and remove whitespace at both ends. Two shifts belong to the same worker when their normalised names are equal; results are keyed by the normalised name.

## local_day(ts, offset)

`ts` is a date-time written as in a shift. Returns the date (`"YYYY-MM-DD"`) that a wall clock at UTC offset `offset` shows at the instant `ts`.

## shift_pay(shift, config, overtime_seconds=0)

Let `s` be the length of the shift in seconds, `r` the base rate, `m` the multiplier of its kind, `o` the overtime multiplier and `v = overtime_seconds` (`0 <= v <= s`, otherwise `ValueError`): the last `v` seconds of the shift are overtime. Returns `((s - v) * r * m + v * r * m * o) / 3600`, rounded to cents.

## payroll(shifts, config)

Groups the shifts by worker. For each worker, takes the worker's shifts in order of their start instant (equal starts keep input order) and counts worked seconds: once the running total reaches `overtime_after * 3600`, every later second is overtime (so a shift can be partly overtime). Two shifts of one worker that overlap in time raise `ValueError` (a shift may start at the instant the previous one ends). Returns a dict from normalised name to a dict with:

- `"hours"`: the worker's total seconds / 3600, rounded to cents, as a str;
- `"pay"`: the sum of `shift_pay` over the worker's shifts, each with its overtime seconds, as a str;
- `"days"`: the sorted list of the distinct `local_day(start, site_offset)` of the worker's shifts;
- `"flags"`: a sorted list that holds `"overtime"` when the worker has any overtime seconds and `"night"` when the worker has any night shift (an empty list otherwise).

## rank_earners(result, n=None)

`result` is a dict as `payroll` returns it. Returns the names ordered by pay, highest first; equal pays are ordered by name in plain code-point order (Python's default string order). With `n`, only the first `n` names.

## format_report(result)

One line per worker, in `rank_earners` order: the name left-aligned in 20 characters, then the hours right-aligned in 8 characters, then the pay right-aligned in 10 characters. Lines are joined with `\n` (no newline at the end). An empty result gives `""`.

## Tests

`cd e2 && python3 -m unittest tests.test_visible` runs the visible tests. They are a sample only.
