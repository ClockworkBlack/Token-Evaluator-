#!/usr/bin/env python3
"""Benchmark suite v3 for `evaluator.py bench`: two checked replacements for the level 4 and level 5 tasks, built to
show more than pass or fail, and the same three levels (4, 5 and 6) without tools. Python 3.8+, stdlib only.

  level 4  definition-audit   replaces `definition`: audit the revenue of one quarter from invoices, credit notes
                              and exchange rates under a data dictionary and a changelog; eight figures, each exact
                              to the cent, each checked on its own
  level 5  bugfix-library     replaces `bugfix`: a small package with eleven seeded bugs and a README that is its
                              specification; two bugs show in the visible tests, nine do not; fourteen checks

Why: in the December 2026 baseline every model at every effort passed `bugfix` (60 of 60) and everything but
Haiku at low effort passed `definition`, so neither separated the models, and a failed `definition` run said only
that the number was wrong. These two tasks are built so that a run that is not fully right still shows how far it got:
a grader returns `(passed, checks, note)`, the bench stores the checks, their score and the note in the run's row.

The rules these tasks follow, so that they are fair as well as harder (EVALUATOR.md, "Suite v3"):
  * Every behaviour that is graded is written in the task's own documents. Nothing is graded that a careful reader of
    the README, the data dictionary and the changelog could not know.
  * Every seeded bug and every planted trap is shown to matter: the offline selftest builds the task once for each
    bug or rule (a copy with only that bug, a reference run with only that rule broken) and checks that exactly the
    intended check, or at least one reported figure, changes. A rule that changes no answer is not in the task.
  * Any correct way to fix a bug or work out a figure passes: the graders test behaviour, never code text.
  * The reference answers are worked out twice, in two different ways, and must agree.
  * Passing means every check passes. The checks are recorded either way, so a run that fails still shows what it
    got right (`score`) and, for the audit, which known mistake its figures match.

The difficulty of both tasks was ESTIMATED until they were run live on a cheap model and a mid model; the probe
v3-cal-1 (calibration/v3-cal-1, 2026-12-14) has now run them (Haiku low and Sonnet medium, 3 repeats): both of these tool
versions were passed every time by both settings and do not separate them, so they are re-made as definition-audit-v4 and
bugfix-library-v4 in bench_suite4.py (they, and their hashes, stay as they are here). The levels (4 and 5) are the places
they take in the ladder (EVALUATOR.md). The hash of each task
covers its prompt, files and permissions, as for every task; a change needs a new suite name.

Both tasks are `spare` (not part of `--tasks all`, which stays the ten v1/v2 tasks of the December baseline) and say
which task they `replaces`; `--tasks ladder2` is the same ladder with them in place of the two they replace.

Without tools (`--tasks notools`, three more spare tasks, each naming the task it is the version of):

  level 4  definition-audit-notools   the audit on its planted cases only (66 invoice rows, 17 credit notes), every
                                      file pasted into the prompt; the same eight figures in a JSON reply
  level 5  bugfix-library-notools     the same package and the same fourteen checks; the buggy files are pasted into the
                                      prompt and the reply gives the corrected files in fenced blocks
  level 6  csv-merge-notools          csv-merge's own three files pasted into the prompt; each region's revenue in a JSON
                                      reply (three checks)

Level status (v3-cal-1, MEASURED, Haiku low against Sonnet medium, 3 repeats each): definition-audit-notools at level 4
and bugfix-library-notools at level 5 separate them (Haiku passed 1 of 3 and 2 of 3, Sonnet 3 of 3 each time), so those two
levels are MEASURED; csv-merge-notools was passed by both every time, so it is re-made as csv-merge-notools-v4 in
bench_suite4.py (ESTIMATED).

They run with no tools at all, so the model works the answer out by reasoning, as in the baseline's ledger and inventory
tasks. The data, the documents, the hidden checks and the tolerances are those of the tool versions, so what separates a
task from its no-tools version is the tools. (The audit is the one exception: a hand-worked audit of 265 invoice rows is
not in the same class, so it is the planted cases only, with the same rules and the same twenty-one known mistakes.)"""
import csv
import hashlib
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN, ROUND_HALF_UP
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bench_suite2 as s2  # noqa: E402

SUITE = "v3"
UTC = timezone.utc
TOOLS = "Bash(python3 *) Read Edit Write Glob Grep"
AUDIT_TOOLS = "Bash(python3 *) Read Glob Grep"


# ================================================================== level 5: bugfix-library

BL_README = """# invoicekit

Small helpers for invoices. **This file is the specification:** every function must behave as written here for every
valid input, not only for the examples. Amounts are integer cents (`int`) and dates are `datetime.date`. `holidays` is
a set of dates. All arithmetic is exact: nothing here uses floating point.

## invoicekit/money.py

### `parse_money(text) -> int`

Turns written money into cents. The text may have spaces around it and has this form, in this order:

1. a sign: either a leading `-`, or the whole amount in parentheses `( )`, which also means negative (not both);
2. an optional `$`;
3. the dollars: either plain digits (`1234`) or digits in groups of three divided by commas (`1,234`, `12,345,678`;
   the first group has one to three digits);
4. optionally a decimal point followed by one or two digits (`.5` is 50 cents).

Examples: `"$1,234.50"` is `123450`, `"(12.5)"` is `-1250`, `"-0.05"` is `-5`, `"7"` is `700`.
The result is exact for every amount, however many digits it has. Any other text raises `ValueError` (for instance
`""`, `"abc"`, `"1.234"`, `"12."`, `".50"`, `"$-5"`, `"1,23"`).

### `format_money(cents) -> str`

The amount as `$`, the dollars with a comma between each group of three digits, a point and two digits of cents. A
negative amount has `-` in front of the `$`.

Examples: `1250` is `"$12.50"`, `-1250` is `"-$12.50"`, `5` is `"$0.05"`, `123456789` is `"$1,234,567.89"`.

### `allocate(total, weights) -> list`

Splits `total` cents between the parts in proportion to `weights` (a list of non-negative integers) so that the parts
add up to exactly `total`. Each part first gets its exact share rounded down; the cents still left over are then given
out one at a time, first to the part whose share lost the most in the rounding, then to the next, and so on; parts that
lost the same go in order from the first to the last. A negative `total` is split as its absolute value and every part
is negated. A part with weight 0 gets 0. Raises `ValueError` if `weights` is empty, has a negative weight or adds up
to 0.

Examples: `allocate(100, [1, 1, 1])` is `[34, 33, 33]`, `allocate(-100, [1, 2])` is `[-33, -67]`.

## invoicekit/dates.py

### `is_business_day(day, holidays=frozenset()) -> bool`

Monday to Friday, unless the day is in `holidays`.

### `add_business_days(start, n, holidays=frozenset()) -> date`

The date `n` business days after `start`: step forward one calendar day at a time and count the days that are business
days; the answer is the day on which the count reaches `n`. `start` itself is never counted, whether or not it is a
business day. `n == 0` returns `start` unchanged and `n < 0` raises `ValueError`.

Example: Friday 2026-03-06 plus 1 is Monday 2026-03-09.

### `due_date(issued, terms_days, holidays=frozenset()) -> date`

`issued` plus `terms_days` calendar days (`terms_days` is not negative). If that day is not a business day, the next
business day after it.

Example: `due_date(date(2026, 3, 2), 30)` is Wednesday 2026-04-01; with `holidays={date(2026, 4, 1)}` it is Thursday
2026-04-02.

## invoicekit/fees.py

### `late_fee(balance_cents, days_overdue, monthly_bps=150, grace_days=5, cap_bps=1000) -> int`

The late fee in cents (an `int`) on an unpaid balance.

- It is `0` when the balance is zero or negative, and when `days_overdue <= grace_days`.
- Otherwise the fee is `balance * monthly_bps / 10000 * days_overdue / 30`: it counts all the days overdue, the grace
  days included, and a month is 30 days.
- The fee is never more than `balance * cap_bps / 10000`.
- The fee is worked out exactly and rounded once, at the end, to the nearest cent; an exact half cent rounds up.

Example: `late_fee(10000, 30)` is `150`.

## invoicekit/report.py

### `month_key(day) -> str`

`"YYYY-MM"`: four digits of year, a hyphen and two digits of month (`"2025-11"`, `"2026-03"`).

### `summarize(invoices, start=None) -> list`

`invoices` is a list of dicts `{"customer": str, "cents": int, "date": date}`. Returns the total `cents` of each customer
as a list of `(customer, total)` tuples: the highest total first, and customers with the same total in alphabetical
order of name. If `start` (a dict of customer to cents) is given, that is, it is not `None`, its amounts are the starting
totals. The arguments are never changed, and a call never affects any other call: the same call always gives the same
result.

### `monthly_totals(invoices) -> dict`

The total `cents` of the invoices in each month, keyed by `month_key` of the invoice's date, with the months in
chronological order (oldest first).
"""

BL_INIT = '''"""invoicekit: small helpers for invoices (see README.md)."""
from .money import parse_money, format_money, allocate
from .dates import is_business_day, add_business_days, due_date
from .fees import late_fee
from .report import month_key, summarize, monthly_totals

__all__ = ["parse_money", "format_money", "allocate", "is_business_day", "add_business_days", "due_date",
           "late_fee", "month_key", "summarize", "monthly_totals"]
'''

BL_MONEY = r'''"""Money helpers. Amounts are integer cents."""
import re

_AMOUNT = re.compile(r"([0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.([0-9]{1,2}))?")


def parse_money(text):
    """Written amount to integer cents (see README.md)."""
    s = text.strip()
    negative = False
    if len(s) >= 2 and s[0] == "(" and s[-1] == ")":
        negative, s = True, s[1:-1]
    elif s.startswith("-"):
        negative, s = True, s[1:]
    if s.startswith("$"):
        s = s[1:]
    m = _AMOUNT.fullmatch(s)
    if m is None:
        raise ValueError("not an amount: %r" % (text,))
    whole = int(m.group(1).replace(",", ""))
    frac = int((m.group(2) or "").ljust(2, "0"))
    cents = whole * 100 + frac
    return -cents if negative else cents


def format_money(cents):
    """Integer cents to text such as $1,234.50 or -$12.50 (see README.md)."""
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(cents), 100)
    return "%s$%s.%02d" % (sign, "{:,}".format(whole), frac)


def allocate(total, weights):
    """Split total cents in proportion to weights, largest remainder first (see README.md)."""
    weights = list(weights)
    if not weights or any(w < 0 for w in weights) or sum(weights) == 0:
        raise ValueError("weights must not be empty or negative and must not add up to 0")
    sign = -1 if total < 0 else 1
    amount = abs(total)
    whole = sum(weights)
    parts = [amount * w // whole for w in weights]
    rest = [amount * w % whole for w in weights]
    order = sorted(range(len(weights)), key=lambda i: (-rest[i], i))
    for i in order[:amount - sum(parts)]:
        parts[i] += 1
    return [sign * p for p in parts]
'''

BL_DATES = '''"""Business-day helpers."""
from datetime import timedelta


def is_business_day(day, holidays=frozenset()):
    """Monday to Friday, unless the day is a holiday (see README.md)."""
    return day.weekday() < 5 and day not in holidays


def add_business_days(start, n, holidays=frozenset()):
    """The date n business days after start (see README.md)."""
    if n < 0:
        raise ValueError("n must not be negative")
    day = start
    left = n
    while left > 0:
        day += timedelta(days=1)
        if is_business_day(day, holidays):
            left -= 1
    return day


def due_date(issued, terms_days, holidays=frozenset()):
    """The day an invoice is due: issued plus terms_days, moved on to a business day (see README.md)."""
    day = issued + timedelta(days=terms_days)
    while not is_business_day(day, holidays):
        day += timedelta(days=1)
    return day
'''

BL_FEES = '''"""Late fees."""
from fractions import Fraction


def late_fee(balance_cents, days_overdue, monthly_bps=150, grace_days=5, cap_bps=1000):
    """The late fee in cents on an unpaid balance (see README.md)."""
    if balance_cents <= 0 or days_overdue <= grace_days:
        return 0
    fee = Fraction(balance_cents * monthly_bps * days_overdue, 10000 * 30)
    cap = Fraction(balance_cents * cap_bps, 10000)
    return int(min(fee, cap) + Fraction(1, 2))
'''

BL_REPORT = '''"""Invoice reports."""


def month_key(day):
    """The month of a date as YYYY-MM (see README.md)."""
    return "%04d-%02d" % (day.year, day.month)


def summarize(invoices, start=None):
    """The total of each customer, highest first (see README.md)."""
    totals = {} if start is None else dict(start)
    for inv in invoices:
        totals[inv["customer"]] = totals.get(inv["customer"], 0) + inv["cents"]
    return sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))


def monthly_totals(invoices):
    """The total of each month, oldest first (see README.md)."""
    totals = {}
    for inv in invoices:
        key = month_key(inv["date"])
        totals[key] = totals.get(key, 0) + inv["cents"]
    return dict(sorted(totals.items()))
'''

BL_VISIBLE = '''import unittest
from datetime import date

from invoicekit import (parse_money, format_money, allocate, is_business_day, add_business_days, due_date,
                        late_fee, month_key, summarize, monthly_totals)


def inv(customer, cents, day):
    return {"customer": customer, "cents": cents, "date": day}


class MoneyTests(unittest.TestCase):
    def test_parse_money(self):
        self.assertEqual(parse_money("12.50"), 1250)
        self.assertEqual(parse_money("$1,234.50"), 123450)
        self.assertEqual(parse_money("(3.25)"), -325)
        self.assertEqual(parse_money("1234.56"), 123456)
        with self.assertRaises(ValueError):
            parse_money("abc")

    def test_format_money(self):
        self.assertEqual(format_money(1250), "$12.50")
        self.assertEqual(format_money(-500), "-$5.00")
        self.assertEqual(format_money(123456789), "$1,234,567.89")

    def test_allocate(self):
        self.assertEqual(allocate(100, [1, 1, 1, 1]), [25, 25, 25, 25])
        self.assertEqual(allocate(90, [1, 2]), [30, 60])
        with self.assertRaises(ValueError):
            allocate(100, [])


class DateTests(unittest.TestCase):
    def test_business_day(self):
        self.assertTrue(is_business_day(date(2026, 3, 2)))                    # a Monday
        self.assertFalse(is_business_day(date(2026, 3, 7)))                   # a Saturday
        self.assertFalse(is_business_day(date(2026, 3, 2), {date(2026, 3, 2)}))

    def test_add_business_days(self):
        self.assertEqual(add_business_days(date(2026, 3, 6), 1), date(2026, 3, 9))
        self.assertEqual(add_business_days(date(2026, 3, 2), 5), date(2026, 3, 9))
        self.assertEqual(add_business_days(date(2026, 3, 2), 0), date(2026, 3, 2))

    def test_due_date_moves_off_weekends(self):
        self.assertEqual(due_date(date(2026, 3, 2), 14), date(2026, 3, 16))
        self.assertEqual(due_date(date(2026, 3, 6), 30), date(2026, 4, 6))


class FeeTests(unittest.TestCase):
    def test_late_fee(self):
        self.assertEqual(late_fee(10000, 30), 150)
        self.assertEqual(late_fee(10000, 6), 30)
        self.assertEqual(late_fee(10000, 400), 1000)
        self.assertEqual(late_fee(0, 30), 0)
        self.assertEqual(late_fee(10000, 3), 0)

    def test_the_grace_period_is_free(self):
        self.assertEqual(late_fee(10000, 5), 0)


class ReportTests(unittest.TestCase):
    def test_summarize_puts_the_highest_total_first(self):
        invoices = [inv("beta", 500, date(2025, 11, 3)), inv("alpha", 700, date(2025, 11, 9)),
                    inv("beta", 100, date(2025, 12, 2))]
        self.assertEqual(summarize(invoices), [("alpha", 700), ("beta", 600)])

    def test_months(self):
        self.assertEqual(month_key(date(2025, 11, 5)), "2025-11")
        invoices = [inv("a", 100, date(2025, 12, 3)), inv("b", 200, date(2025, 11, 20)), inv("a", 50, date(2025, 11, 2))]
        self.assertEqual(list(monthly_totals(invoices).items()), [("2025-11", 250), ("2025-12", 100)])


if __name__ == "__main__":
    unittest.main()
'''

BL_SRC = {"invoicekit/__init__.py": BL_INIT, "invoicekit/money.py": BL_MONEY, "invoicekit/dates.py": BL_DATES,
          "invoicekit/fees.py": BL_FEES, "invoicekit/report.py": BL_REPORT}

# The seeded bugs: exact-once text patches of the correct package. `check` is the hidden check that finds it;
# `visible` says whether test_visible.py fails because of it. `luck` is why the visible tests do not notice the others.
BL_BUGS = [
    {"id": "V1", "check": "late_fee_grace", "visible": True, "path": "invoicekit/fees.py",
     "old": "if balance_cents <= 0 or days_overdue <= grace_days:",
     "new": "if balance_cents <= 0 or days_overdue < grace_days:",
     "what": "the grace period ends a day early: a balance exactly at the last grace day is charged"},
    {"id": "V2", "check": "summary_order", "visible": True, "path": "invoicekit/report.py",
     "old": "key=lambda kv: (-kv[1], kv[0]))", "new": "key=lambda kv: (kv[1], kv[0]))",
     "what": "summarize lists the lowest total first"},
    {"id": "L1", "check": "parse_money_exact", "visible": False, "path": "invoicekit/money.py",
     "old": ('    whole = int(m.group(1).replace(",", ""))\n'
             '    frac = int((m.group(2) or "").ljust(2, "0"))\n'
             '    cents = whole * 100 + frac\n'),
     "new": '    cents = int(float(m.group(1).replace(",", "") + "." + (m.group(2) or "0")) * 100)\n',
     "what": "parse_money goes through a float and truncates: 19.99 becomes 1998 cents",
     "luck": "the visible amounts (12.50, 1,234.50, 3.25, 1234.56) happen to come out right in floating point"},
    {"id": "L2", "check": "format_money_negative", "visible": False, "path": "invoicekit/money.py",
     "old": ('    whole, frac = divmod(abs(cents), 100)\n'
             '    return "%s$%s.%02d" % (sign, "{:,}".format(whole), frac)\n'),
     "new": ('    whole, frac = divmod(cents, 100)\n'
             '    return "%s$%s.%02d" % (sign, "{:,}".format(abs(whole)), frac)\n'),
     "what": "format_money rounds a negative amount the wrong way: -1250 gives -$13.50",
     "luck": "the visible negative amount, -500, is a whole number of dollars, where the two ways agree"},
    {"id": "L3", "check": "allocate_largest_remainder", "visible": False, "path": "invoicekit/money.py",
     "old": ('    order = sorted(range(len(weights)), key=lambda i: (-rest[i], i))\n'
             '    for i in order[:amount - sum(parts)]:\n'
             '        parts[i] += 1\n'),
     "new": ('    for i in range(amount - sum(parts)):\n'
             '        parts[i] += 1\n'),
     "what": "allocate gives the leftover cents to the first parts, not to the parts with the largest remainders",
     "luck": "the visible splits have no leftover cents"},
    {"id": "L4", "check": "business_days", "visible": False, "path": "invoicekit/dates.py",
     "old": ('    day = start\n'
             '    left = n\n'),
     "new": ('    day = start\n'
             '    while not is_business_day(day, holidays):\n'
             '        day += timedelta(days=1)\n'
             '    left = n\n'),
     "what": "add_business_days moves a start that falls on a weekend or holiday to the next business day before counting",
     "luck": "the visible starts are all business days"},
    {"id": "L5", "check": "due_date_holidays", "visible": False, "path": "invoicekit/dates.py",
     "old": ('    day = issued + timedelta(days=terms_days)\n'
             '    while not is_business_day(day, holidays):\n'),
     "new": ('    day = issued + timedelta(days=terms_days)\n'
             '    while day.weekday() >= 5:\n'),
     "what": "due_date skips weekends but ignores the holidays",
     "luck": "the visible due dates fall on weekends or ordinary days, never on a holiday"},
    {"id": "L6", "check": "late_fee_rounding", "visible": False, "path": "invoicekit/fees.py",
     "old": "    return int(min(fee, cap) + Fraction(1, 2))\n",
     "new": "    return round(min(fee, cap))\n",
     "what": "late_fee rounds an exact half cent to the even cent (2.5 gives 2) instead of up",
     "luck": "no visible fee ends in exactly half a cent"},
    {"id": "L7", "check": "summary_no_shared_state", "visible": False, "path": "invoicekit/report.py",
     "old": ('def summarize(invoices, start=None):\n'
             '    """The total of each customer, highest first (see README.md)."""\n'
             '    totals = {} if start is None else dict(start)\n'),
     "new": ('def summarize(invoices, start={}):\n'
             '    """The total of each customer, highest first (see README.md)."""\n'
             '    totals = start\n'),
     "what": "summarize keeps its totals in a shared default dict, so one call leaks into the next and into a start dict",
     "luck": "the visible tests call summarize once"},
    {"id": "L8", "check": "late_fee_cap", "visible": False, "path": "invoicekit/fees.py",
     "old": "    cap = Fraction(balance_cents * cap_bps, 10000)\n",
     "new": "    cap = Fraction(balance_cents * cap_bps // 10000)\n",
     "what": "late_fee cuts the cap down to whole cents before comparing, so a capped fee ends a cent low",
     "luck": "the visible capped balance has a whole-cent cap"},
    {"id": "L9", "check": "month_keys", "visible": False, "path": "invoicekit/report.py",
     "old": '    return "%04d-%02d" % (day.year, day.month)\n',
     "new": '    return "%04d-%d" % (day.year, day.month)\n',
     "what": "month_key does not pad the month: 2026-3, and the months of monthly_totals sort wrongly",
     "luck": "the visible months are November and December, which have two digits anyway"},
]

BL_CHECKS = ["visible_tests", "late_fee_grace", "summary_order", "parse_money_exact", "format_money_negative",
             "allocate_largest_remainder", "business_days", "due_date_holidays", "late_fee_rounding", "late_fee_cap",
             "summary_no_shared_state", "month_keys", "regression", "files_intact"]

BL_PROMPT = ("The Python package invoicekit/ has bugs. README.md is its specification: make every function behave as "
             "the README says for every valid input, not only for the inputs in test_visible.py (run it with "
             "`python3 test_visible.py`; it does not cover everything). Hidden checks test each documented behaviour. "
             "Do not edit README.md or test_visible.py, and keep the function names and parameters. Reply DONE when "
             "finished.")

BL_API = {"parse_money": ["text"], "format_money": ["cents"], "allocate": ["total", "weights"],
          "is_business_day": ["day", "holidays"], "add_business_days": ["start", "n", "holidays"],
          "due_date": ["issued", "terms_days", "holidays"],
          "late_fee": ["balance_cents", "days_overdue", "monthly_bps", "grace_days", "cap_bps"],
          "month_key": ["day"], "summarize": ["invoices", "start"], "monthly_totals": ["invoices"]}


def bl_files(bugs="all"):
    """The files of the task: README, visible tests and the package with the chosen seeded bugs applied (a list of
    ids, "all" or an empty list for the correct package). Raises if a patch does not apply exactly once."""
    files = dict(BL_SRC)
    ids = [b["id"] for b in BL_BUGS] if bugs == "all" else list(bugs)
    for b in BL_BUGS:
        if b["id"] in ids:
            text = files[b["path"]]
            if text.count(b["old"]) != 1:
                raise ValueError("bug %s: its text occurs %d times in %s" % (b["id"], text.count(b["old"]), b["path"]))
            files[b["path"]] = text.replace(b["old"], b["new"])
    files["README.md"] = BL_README
    files["test_visible.py"] = BL_VISIBLE
    return files


# ---- the hidden checks. Each group runs in a fresh Python process (`python3 bench_suite3.py --group ROOT NAME OUT`),
# so a bug that hangs or leaks state can only hurt its own check. The references are written apart from the package.

class _Bad(Exception):
    pass


def _eq(label, got, want):
    if type(got) is not type(want) or got != want:
        raise _Bad("%s gave %r, expected %r" % (label, got, want))


def _group3(n):
    s, parts = str(n), []
    while len(s) > 3:
        parts.insert(0, s[-3:])
        s = s[:-3]
    parts.insert(0, s)
    return ",".join(parts)


def ref_format_money(c):
    s = str(abs(c)).rjust(3, "0")
    return ("-" if c < 0 else "") + "$" + _group3(int(s[:-2])) + "." + s[-2:]


def ref_allocate(total, weights):
    sign, amount, whole = (-1 if total < 0 else 1), abs(total), sum(weights)
    exact = [Fraction(amount * w, whole) for w in weights]
    parts = [int(x) for x in exact]
    order = sorted(range(len(weights)), key=lambda i: (-(exact[i] - parts[i]), i))
    for i in order[:amount - sum(parts)]:
        parts[i] += 1
    return [sign * p for p in parts]


def ref_add_business_days(start, n, hol):
    if n == 0:
        return start
    found = 0
    for k in range(1, 5000):
        d = start + timedelta(days=k)
        if d.weekday() < 5 and d not in hol:
            found += 1
            if found == n:
                return d
    raise ValueError("no such date")


def ref_due_date(issued, terms, hol):
    raw = issued + timedelta(days=terms)
    for k in range(0, 5000):
        d = raw + timedelta(days=k)
        if d.weekday() < 5 and d not in hol:
            return d
    raise ValueError("no such date")


def ref_late_fee(balance, days, mbps=150, grace=5, cap=1000):
    if balance <= 0 or days <= grace:
        return 0
    x = min(Fraction(balance * mbps * days, 300000), Fraction(balance * cap, 10000))
    return (2 * x.numerator + x.denominator) // (2 * x.denominator)


def ref_summarize(invoices, start=None):
    totals = dict(start or {})
    for i in invoices:
        totals[i["customer"]] = totals.get(i["customer"], 0) + i["cents"]
    return sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))


def _written(cents, rng):
    """A text form of a non-negative amount that the README accepts."""
    whole, frac = divmod(cents, 100)
    w = _group3(whole) if (whole >= 1000 and rng.random() < 0.6) else str(whole)
    if frac == 0 and rng.random() < 0.3:
        f = ""
    elif frac % 10 == 0 and rng.random() < 0.4:
        f = ".%d" % (frac // 10)
    else:
        f = ".%02d" % frac
    return ("$" if rng.random() < 0.5 else "") + w + f


def _signed(cents, rng):
    """(text, exact cents) for an amount, written positive, with a minus sign or in parentheses, maybe in spaces."""
    body = _written(abs(cents), rng)
    form = rng.choice(["pos", "minus", "paren"]) if cents else rng.choice(["pos", "minus", "paren"])
    text = body if form == "pos" else ("-" + body if form == "minus" else "(" + body + ")")
    want = abs(cents) if form == "pos" else -abs(cents)
    return " " * rng.randint(0, 2) + text + " " * rng.randint(0, 2), want


def _inv(customer, cents, day):
    return {"customer": customer, "cents": cents, "date": day}


def ck_parse_money(pk):
    rng = random.Random(5101)
    cents = []
    while len(cents) < 120:   # amounts whose float arithmetic is off by a cent
        c = rng.randint(1, 5000000)
        if int(float("%d.%02d" % divmod(c, 100)) * 100) != c:
            cents.append(c)
    cents += [rng.randint(0, 100000000) for _ in range(60)]
    cents += [29, 115, 1999, 435, 820, 1005, 0, 1, 99, 100, 7, 12345]
    cents += [12345678901234567, 90071992547409931, 10 ** 18 + 7, 987654321098765432]   # more digits than a float holds
    for c in cents:
        for _ in range(2):
            text, want = _signed(c, rng)
            _eq("parse_money(%r)" % text, pk.parse_money(text), want)


def ck_format_money(pk):
    rng = random.Random(5102)
    vals = [-1, -5, -9, -99, -100, -101, -1250, -500, -99999, -100000, -123456, -1234567, -99999999, -123456789012,
            0, 5, 1250, 123456789]
    vals += [-rng.randint(1, 10 ** rng.randint(2, 11)) for _ in range(300)]
    vals += [rng.randint(1, 10 ** 9) for _ in range(40)]
    for c in vals:
        _eq("format_money(%d)" % c, pk.format_money(c), ref_format_money(c))


def ck_allocate(pk):
    rng = random.Random(5103)
    cases = [(100, [1, 2]), (-100, [1, 2]), (100, [1, 1, 1]), (1, [1, 1]), (5, [0, 3, 3]), (10, [3, 3, 3, 1]),
             (7, [2, 3, 5]), (0, [4, 4]), (1, [1, 2, 3]), (2, [1, 1, 1]), (-7, [3, 1, 1, 1]), (99, [1, 1, 1, 1, 1, 1, 1])]
    for _ in range(400):
        w = [rng.randint(0, 9) for _ in range(rng.randint(1, 7))]
        if not any(w):
            w[rng.randrange(len(w))] = rng.randint(1, 9)
        cases.append((rng.randint(-5000, 5000), w))
    for total, w in cases:
        got = pk.allocate(total, list(w))
        _eq("allocate(%d, %r)" % (total, w), got, ref_allocate(total, w))
        if sum(got) != total:
            raise _Bad("allocate(%d, %r) adds up to %d" % (total, w, sum(got)))


def ck_business_days(pk):
    rng = random.Random(5104)
    d0 = date(2026, 1, 1)
    for k in range(21):   # every weekday and weekend day as a start
        start = d0 + timedelta(days=k)
        for n in range(0, 9):
            _eq("add_business_days(%s, %d)" % (start, n), pk.add_business_days(start, n), ref_add_business_days(start, n, frozenset()))
    for _ in range(300):
        start = d0 + timedelta(days=rng.randint(0, 500))
        n = rng.randint(0, 30)
        hol = set(start + timedelta(days=rng.randint(0, 40)) for _ in range(rng.randint(0, 5)))
        got = pk.add_business_days(start, n, hol) if rng.random() < 0.5 else pk.add_business_days(start, n, holidays=hol)
        _eq("add_business_days(%s, %d, %s)" % (start, n, sorted(hol)), got, ref_add_business_days(start, n, hol))


def ck_due_date(pk):
    rng = random.Random(5105)
    d0 = date(2026, 1, 1)
    for _ in range(400):
        issued = d0 + timedelta(days=rng.randint(0, 500))
        terms = rng.choice([0, 1, 7, 14, 15, 21, 30, 45, 60, 90, rng.randint(0, 120)])
        raw = issued + timedelta(days=terms)
        hol = set()
        if rng.random() < 0.85:
            hol.add(raw)
            for _k in range(rng.randint(0, 3)):
                hol.add(raw + timedelta(days=rng.randint(1, 5)))
        if rng.random() < 0.3:
            hol.add(raw - timedelta(days=rng.randint(1, 3)))
        got = pk.due_date(issued, terms, hol) if rng.random() < 0.5 else pk.due_date(issued, terms, holidays=hol)
        _eq("due_date(%s, %d, %s)" % (issued, terms, sorted(hol)), got, ref_due_date(issued, terms, hol))


def _no_tie(b, d, mbps, cap):
    return Fraction(b * mbps * d, 300000) % 1 != Fraction(1, 2)


def ck_late_fee_grace(pk):
    for mbps, grace, cap in [(150, 5, 1000), (100, 3, 500), (200, 10, 2000), (75, 30, 1000), (150, 1, 1000)]:
        b = 1000000
        for d in sorted(set([0, 1, grace - 1, grace])):
            if 0 <= d <= grace:
                _eq("late_fee(%d, %d, %d, %d, %d)" % (b, d, mbps, grace, cap),
                    pk.late_fee(b, d, monthly_bps=mbps, grace_days=grace, cap_bps=cap), 0)
        d = grace + 1
        if not _no_tie(b, d, mbps, cap):
            raise AssertionError("the check's own case is a tie")
        _eq("late_fee(%d, %d, %d, %d, %d)" % (b, d, mbps, grace, cap),
            pk.late_fee(b, d, mbps, grace, cap), ref_late_fee(b, d, mbps, grace, cap))
    _eq("late_fee(1000000, 5)", pk.late_fee(1000000, 5), 0)
    _eq("late_fee(1000000, 6)", pk.late_fee(1000000, 6), ref_late_fee(1000000, 6))


def ck_late_fee_rounding(pk):
    rng = random.Random(5106)
    cases = []
    while len(cases) < 90:   # fees of exactly n and a half cents, the cap out of the way
        mbps = rng.choice([150, 150, 100, 125, 175, 200, 250])
        grace = rng.choice([5, 5, 0, 3, 10])
        cap = rng.choice([1000, 5000, 10000])
        b = rng.randint(100, 200000)
        for d in range(grace + 1, 151):
            if (b * mbps * d) % 300000 == 150000 and Fraction(b * mbps * d, 300000) < Fraction(b * cap, 10000):
                cases.append((b, d, mbps, grace, cap))
                break
    cases += [(500, 10, 150, 5, 1000), (1500, 10, 150, 5, 1000), (5, 100, 1500, 0, 100000)]
    n = 0
    while n < 100:   # and fees with no tie, the cap not cutting a part of a cent
        mbps = rng.choice([150, 100, 125, 175, 200, 250])
        grace = rng.choice([5, 0, 3, 10])
        cap = rng.choice([1000, 5000])
        b, d = rng.randint(1, 500000), rng.randint(grace + 1, 400)
        fee, lim = Fraction(b * mbps * d, 300000), Fraction(b * cap, 10000)
        if fee % 1 != Fraction(1, 2) and (fee < lim or lim.denominator == 1):
            cases.append((b, d, mbps, grace, cap))
            n += 1
    for b, d, mbps, grace, cap in cases:
        got = pk.late_fee(b, d, mbps, grace, cap)
        _eq("late_fee(%d, %d, %d, %d, %d)" % (b, d, mbps, grace, cap), got, ref_late_fee(b, d, mbps, grace, cap))


def ck_late_fee_cap(pk):
    rng = random.Random(5107)
    cases = [(105, 1000, 1000), (1099, 1000, 2000), (333, 1500, 1000), (7, 500, 1000), (9999, 1000, 365)]
    while len(cases) < 120:
        cap = rng.choice([1000, 500, 250, 1500, 333, 1250])
        b = rng.randint(11, 99999)
        if (b * cap) % 10000 != 5000:
            cases.append((b, cap, rng.randint(400, 3000)))
    for b, cap, d in cases:
        if Fraction(b * cap, 10000) % 1 == Fraction(1, 2):
            continue
        got = pk.late_fee(b, d, cap_bps=cap)
        _eq("late_fee(%d, %d, cap_bps=%d)" % (b, d, cap), got, ref_late_fee(b, d, cap=cap))


def ck_summary_order(pk):
    rng = random.Random(5108)
    d = date(2026, 1, 15)
    inv = [_inv("beta", 500, d), _inv("alpha", 700, d), _inv("beta", 100, d), _inv("delta", 300, d), _inv("charlie", 300, d),
           _inv("echo", 600, d), _inv("bravo", 600, d)]
    inv += [_inv(rng.choice(["amy", "bo", "cy", "di", "ed", "flo", "gus", "hal"]), rng.choice([100, 200, 300, 500]), d)
            for _ in range(40)]
    _eq("summarize(...)", pk.summarize(inv), ref_summarize(inv))   # the one call this check makes


def ck_summary_state(pk):
    d = date(2026, 1, 15)
    inv1 = [_inv("a", 100, d), _inv("b", 50, d)]
    inv2 = [_inv("c", 70, d)]
    keep1, keep2 = [dict(i) for i in inv1], [dict(i) for i in inv2]
    r1 = pk.summarize(inv1)
    r2 = pk.summarize(inv2)
    if dict(r1) != {"a": 100, "b": 50}:
        raise _Bad("summarize(inv1) gave %r" % (r1,))
    if dict(r2) != {"c": 70}:
        raise _Bad("a second call gave %r, expected only c: the first call leaked into it" % (r2,))
    start = {"a": 5}
    r3 = pk.summarize(inv2, start)
    if start != {"a": 5}:
        raise _Bad("summarize changed the start dict it was given: %r" % (start,))
    if dict(r3) != {"a": 5, "c": 70}:
        raise _Bad("summarize(inv2, start) gave %r" % (r3,))
    r4 = pk.summarize(inv2, start)
    if dict(r4) != dict(r3):
        raise _Bad("the same call gave %r and then %r" % (r3, r4))
    r5 = pk.summarize(inv2, start=None)
    if dict(r5) != {"c": 70}:
        raise _Bad("a call without start gave %r after calls with one" % (r5,))
    r6 = pk.summarize([])
    if r6 != []:
        raise _Bad("summarize([]) gave %r after other calls" % (r6,))
    if inv1 != keep1 or inv2 != keep2:
        raise _Bad("summarize changed the invoices it was given")


def ck_month_keys(pk):
    for y in (2024, 2025, 2026):
        for m in range(1, 13):
            _eq("month_key(%d-%02d-15)" % (y, m), pk.month_key(date(y, m, 15)), "%04d-%02d" % (y, m))
    rng = random.Random(5110)
    inv = []
    for _ in range(80):
        y, m = rng.choice([(2025, k) for k in range(7, 13)] + [(2026, k) for k in range(1, 5)])
        inv.append(_inv(rng.choice("abc"), rng.randint(1, 900), date(y, m, rng.randint(1, 28))))
    want = {}
    for i in inv:
        k = "%04d-%02d" % (i["date"].year, i["date"].month)
        want[k] = want.get(k, 0) + i["cents"]
    got = pk.monthly_totals(inv)
    _eq("monthly_totals(...) as a list", list(got.items()), sorted(want.items()))


def ck_regression(pk):
    """Documented behaviour that is right in the buggy package too and must stay right."""
    for text, want in [("100", 10000), ("0", 0), ("12.50", 1250), ("$1,234.50", 123450), ("(12.5)", -1250),
                       ("-$0.50", -50), ("1,000", 100000), ("  7.25  ", 725), ("-3", -300), ("(3.25)", -325),
                       ("0.25", 25), ("$5", 500), ("12,345,678.75", 1234567875), ("-0.75", -75), ("($1,000.50)", -100050)]:
        _eq("parse_money(%r)" % text, pk.parse_money(text), want)
    for text in ["", " ", "abc", "1.234", "12.", ".50", "$-5", "1,23", "1,2345", "12,34,567", "(5", "5)", "(-5)",
                 "--5", "$$5", "1 000", "12.5.0", "1e3", "-", "$", "()", "-(5)"]:
        try:
            got = pk.parse_money(text)
        except ValueError:
            continue
        raise _Bad("parse_money(%r) gave %r, expected ValueError" % (text, got))
    for c, want in [(0, "$0.00"), (5, "$0.05"), (99, "$0.99"), (1250, "$12.50"), (100000, "$1,000.00"),
                    (123456789, "$1,234,567.89"), (-500, "-$5.00"), (-100000, "-$1,000.00")]:
        _eq("format_money(%d)" % c, pk.format_money(c), want)
    for total, w, want in [(0, [1, 2], [0, 0]), (100, [1, 1, 1, 1], [25] * 4), (90, [1, 2], [30, 60]),
                           (60, [0, 1, 2], [0, 20, 40]), (100, [1, 1, 1], [34, 33, 33]), (7, [5], [7])]:
        _eq("allocate(%d, %r)" % (total, w), pk.allocate(total, w), want)
    for w in ([], [-1, 2], [0, 0], [3, -3]):
        try:
            got = pk.allocate(100, w)
        except ValueError:
            continue
        raise _Bad("allocate(100, %r) gave %r, expected ValueError" % (w, got))
    mon, sat, hol = date(2026, 3, 2), date(2026, 3, 7), date(2026, 3, 4)
    _eq("is_business_day(Monday)", pk.is_business_day(mon), True)
    _eq("is_business_day(Saturday)", pk.is_business_day(sat), False)
    _eq("is_business_day(Sunday)", pk.is_business_day(sat + timedelta(days=1)), False)
    _eq("is_business_day(holiday)", pk.is_business_day(hol, {hol}), False)
    _eq("is_business_day(Wednesday)", pk.is_business_day(hol, {sat}), True)
    _eq("is_business_day(Saturday, holiday)", pk.is_business_day(sat, {sat}), False)
    _eq("add_business_days(Mon, 0)", pk.add_business_days(mon, 0), mon)
    _eq("add_business_days(Mon, 5)", pk.add_business_days(mon, 5), date(2026, 3, 9))
    _eq("add_business_days(Fri, 1)", pk.add_business_days(date(2026, 3, 6), 1), date(2026, 3, 9))
    _eq("add_business_days(Fri, 1, {Mon})", pk.add_business_days(date(2026, 3, 6), 1, {date(2026, 3, 9)}), date(2026, 3, 10))
    _eq("add_business_days(Mon, 2, {Tue})", pk.add_business_days(mon, 2, {date(2026, 3, 3)}), date(2026, 3, 5))
    try:
        got = pk.add_business_days(mon, -1)
        raise _Bad("add_business_days(Mon, -1) gave %r, expected ValueError" % (got,))
    except ValueError:
        pass
    _eq("due_date(Mon, 14)", pk.due_date(mon, 14), date(2026, 3, 16))
    _eq("due_date(Mon, 5) on a Saturday", pk.due_date(mon, 5), date(2026, 3, 9))
    _eq("due_date(Mon, 6) on a Sunday", pk.due_date(mon, 6), date(2026, 3, 9))
    _eq("due_date(Fri, 30)", pk.due_date(date(2026, 3, 6), 30), date(2026, 4, 6))
    _eq("due_date(Mon, 0)", pk.due_date(mon, 0), mon)
    for args, want in [((0, 30), 0), ((-500, 30), 0), ((10000, 30), 150), ((10000, 400), 1000), ((10000, 3), 0),
                       ((10000, 6), 30), ((20000, 40, 100, 10, 500), 267)]:
        _eq("late_fee%r" % (args,), pk.late_fee(*args), want)
    _eq("month_key(2025-11-05)", pk.month_key(date(2025, 11, 5)), "2025-11")
    inv = [_inv("a", 100, date(2025, 12, 3)), _inv("b", 200, date(2025, 10, 20)), _inv("a", 50, date(2025, 11, 2)),
           _inv("b", 10, date(2025, 12, 31))]
    _eq("monthly_totals(Oct to Dec)", list(pk.monthly_totals(inv).items()), [("2025-10", 200), ("2025-11", 50), ("2025-12", 110)])
    _eq("summarize([...]) as a dict", dict(pk.summarize(inv, {})), {"a": 150, "b": 210})
    _eq("summarize([...], start) as a dict", dict(pk.summarize(inv, {"c": 9, "a": 1})), {"a": 151, "b": 210, "c": 9})
    _eq("summarize(invoices, start=...) as a dict", dict(pk.summarize(inv[:1], start={})), {"a": 100})
    if not isinstance(pk.summarize(inv, {}), list):
        raise _Bad("summarize does not return a list")


def ck_api(pk):
    import inspect
    for name, params in BL_API.items():
        fn = getattr(pk, name, None)
        if not callable(fn):
            raise _Bad("invoicekit.%s is missing" % name)
        got = list(inspect.signature(fn).parameters)
        if got != params:
            raise _Bad("invoicekit.%s has parameters %r, expected %r" % (name, got, params))
    sig = inspect.signature(pk.late_fee).parameters
    if [sig[k].default for k in ("monthly_bps", "grace_days", "cap_bps")] != [150, 5, 1000]:
        raise _Bad("late_fee's default values changed")


BL_GROUPS = {"parse_money_exact": ck_parse_money, "format_money_negative": ck_format_money,
             "allocate_largest_remainder": ck_allocate, "business_days": ck_business_days,
             "due_date_holidays": ck_due_date, "late_fee_grace": ck_late_fee_grace,
             "late_fee_rounding": ck_late_fee_rounding, "late_fee_cap": ck_late_fee_cap,
             "summary_order": ck_summary_order, "summary_no_shared_state": ck_summary_state,
             "month_keys": ck_month_keys, "regression": ck_regression, "api": ck_api}


def _harness(root, group, out):
    """Run one hidden check group against the package in `root` and write {"ok", "detail"} to `out`."""
    sys.path.append(root)   # last, so a stray file in the task folder cannot hide a library module
    sys.dont_write_bytecode = True
    ok, detail = False, ""
    try:
        import invoicekit as pk
        BL_GROUPS[group](pk)
        ok = True
    except _Bad as e:
        detail = str(e)
    except BaseException as e:   # an import error, a crash, an exit in the candidate's code
        detail = "%s: %s" % (type(e).__name__, str(e))
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"group": group, "ok": ok, "detail": detail[:300]}, f)


def _run(cmd, cwd, timeout, env=None):
    try:
        p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                           timeout=timeout, env=env)
        return p.returncode, p.stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        return None, "timed out after %d seconds" % timeout
    except OSError as e:
        return None, str(e)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


BL_GROUP_SECONDS = 40
BL_TOTAL_SECONDS = 240


def grade_bugfix_library(root, text):
    """(passed, checks, note): every check of BL_CHECKS as True or False, and a short note of what failed first."""
    checks = dict((k, False) for k in BL_CHECKS)
    details = {}
    try:
        side = os.path.abspath(os.path.join(root, ".."))
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        started = time.time()

        def left():
            return max(1, min(BL_GROUP_SECONDS, int(BL_TOTAL_SECONDS - (time.time() - started))))

        # the visible tests, from the grader's own copy of the file
        vt = os.path.join(side, "hidden_visible_tests.py")
        with open(vt, "w", encoding="utf-8") as f:
            f.write(BL_VISIBLE)
        rc, outp = _run([sys.executable, vt], root, left(), dict(env, PYTHONPATH=root))
        checks["visible_tests"] = rc == 0
        if rc != 0:
            details["visible_tests"] = (outp.strip().splitlines() or ["no output"])[-1][:200]
        os.remove(vt)
        results = {}
        for name in list(BL_GROUPS):
            if time.time() - started > BL_TOTAL_SECONDS:
                results[name] = (False, "no time left to run this check")
                continue
            rp = os.path.join(side, "hidden_result_%s.json" % name)
            if os.path.exists(rp):
                os.remove(rp)
            rc, outp = _run([sys.executable, os.path.join(HERE, "bench_suite3.py"), "--group", root, name, rp],
                            side, left(), env)
            try:
                with open(rp, "r", encoding="utf-8") as f:
                    r = json.load(f)
                results[name] = (bool(r["ok"]), r.get("detail") or "")
            except (OSError, ValueError, KeyError):
                results[name] = (False, "the check did not finish (%s)" % ((outp or "no output").strip().splitlines() or ["no output"])[-1][:120])
            finally:
                try:
                    os.remove(rp)
                except OSError:
                    pass
        for name, (ok, detail) in results.items():
            if name != "api":
                checks[name] = ok
                if not ok:
                    details[name] = detail
        intact = all(_read(os.path.join(root, p)) == s.encode("utf-8")
                     for p, s in (("README.md", BL_README), ("test_visible.py", BL_VISIBLE)))
        checks["files_intact"] = bool(intact and results.get("api", (False,))[0])
        if not checks["files_intact"]:
            details["files_intact"] = ("README.md or test_visible.py was changed" if not intact
                                       else results["api"][1])
    except Exception as e:   # a grader never takes the run's measurements down with it
        details["grader"] = "%s: %s" % (type(e).__name__, e)
    failed = [k for k in BL_CHECKS if not checks[k]]
    note = "; ".join("%s: %s" % (k, details.get(k, "failed")) for k in failed[:3])
    if len(failed) > 3:
        note += "; and %d more" % (len(failed) - 3)
    return (not failed), checks, note[:500]


def _read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


# ================================================================== level 4: definition-audit

AU_FIELDS = ["invoices_issued_counted", "billed_net_usd", "recognized_usd", "credit_notes_usd",
             "revenue_2026_01", "revenue_2026_02", "revenue_2026_03", "q1_revenue_usd"]
AU_CHECKS = ["answer_found"] + AU_FIELDS
AU_Q1 = ["2026-01", "2026-02", "2026-03"]
AU_CENT = Decimal("0.01")
AU_CUTOVER = datetime(2026, 2, 1, tzinfo=UTC)
AU_MONTHS = ["%04d-%02d" % (2025 + m // 12, m % 12 + 1) for m in range(16)]   # 2025-01 to 2026-04, the rate table

AU_PROMPT = ("Audit the revenue of Q1 2026 (January to March 2026, UTC). The data is in data/ and the finance team's "
             "definitions are in docs/ (start with docs/DATA_DICTIONARY.md). Work out the figures below exactly, to the "
             "cent, applying every rule the documents give. Reply with one JSON object, and nothing else that looks "
             "like JSON, with these fields: invoices_issued_counted (an integer), billed_net_usd, recognized_usd, "
             "credit_notes_usd, monthly_revenue_usd (an object with the keys \"2026-01\", \"2026-02\" and \"2026-03\") "
             "and q1_revenue_usd. Money figures are US dollars, as numbers.")

AU_DICTIONARY = """# Revenue data dictionary

How finance measures revenue from the files in `data/`. Dates and times are UTC unless a rule says otherwise. A *month*
is a calendar month in UTC, written `YYYY-MM`; *Q1 2026* is the months `2026-01`, `2026-02` and `2026-03`. Money in
reports is US dollars, to the cent. **Half-up rounding** means an exact half cent goes up (0.505 becomes 0.51). Use exact
decimal arithmetic, not floating point.

Rules that changed over time are in `docs/CHANGELOG.md`. Where it gives a rule with a date, that rule applies from that
date.

## Files

- `data/invoices.csv`: one row per invoice row as exported. Columns: `invoice_id`; `customer_id`; `issued_at` (ISO 8601
  with a UTC offset, for example `2026-01-31T23:15:00-05:00`); `currency` (`USD`, `EUR`, `GBP` or `JPY`); `amount` (what
  the customer owes, tax included); `tax` (the tax inside `amount`); `status`; `plan` (`monthly` or `annual`).
  `amount` and `tax` are in `currency`, and JPY has no cents.
- `data/credit_notes.csv`: `credit_id`; `invoice_id`; `issued_at` (as above); `amount` (net of tax, in the currency of the
  invoice it credits).
- `data/customers.csv`: `customer_id`, `name`, `segment` (`enterprise`, `smb` or `internal`).
- `data/test_accounts.txt`: the customer ids of test accounts, one per line. Blank lines and lines starting with `#` are
  ignored.
- `data/fx_rates.csv`: `month`, `currency`, `usd_per_unit`: the US dollars one unit of the currency was worth in that
  month. USD is worth 1 and has no rows.

## Which invoices count

1. **Repeated ids.** If an `invoice_id` is on more than one row, only the last of its rows (the lowest in the file) is
   used. Its earlier rows are ignored entirely: their status, amount and date too.
2. **Status.** An invoice counts only if its status, ignoring spaces around it and capital letters, is `paid`. (`unpaid`,
   `partially_paid`, `void`, `refunded`, `open`, `draft` and `overdue` are not paid.)
3. **Exclusions.** An invoice does not count if its customer's segment is `internal`, or if its customer is in
   `data/test_accounts.txt`.

## Amounts

4. **Net.** Revenue is the amount without tax: net = `amount` - `tax`, in the invoice's currency.
5. **Month.** An invoice's month is the month of its `issued_at` in UTC (convert the offset first).
6. **US dollars.** Net multiplied by the `usd_per_unit` of the invoice's currency for the invoice's month, rounded
   half-up to the cent, for each invoice. That is the invoice's **net USD**. An annual invoice is converted once, at the
   rate of its own month, and then spread (rule 8).

## When revenue is recognized

7. **Monthly plan:** the whole net USD is recognized in the invoice's month.
8. **Annual plan:** the net USD is spread over 12 months, the first of which is the invoice's month. Each of the first 11
   months gets the net USD divided by 12, rounded half-up to the cent. The 12th month gets what is left, so the 12 parts
   add up to the net USD exactly.

## Credit notes

9. A credit note reduces revenue once, in one month, in full. It is not spread, even when it credits an annual invoice.
10. A credit note counts only if the invoice it credits counts (rules 1 to 3). Credit notes of other invoices, and of
    invoice ids that are not in the file, are ignored.
11. **The month it is applied in** is given in `docs/CHANGELOG.md`, under "Credit note timing": the rule in force on the
    credit note's own `issued_at` (UTC) is used.
12. **In dollars:** the credit note's `amount` multiplied by the `usd_per_unit` of the invoice's currency for the month the
    credit is applied in, rounded half-up to the cent, for each credit note.

## Report fields

- `invoices_issued_counted`: how many counted invoices have a month in Q1 2026.
- `billed_net_usd`: the sum of the net USD of those invoices.
- `recognized_usd`: all the revenue recognized in the months of Q1 2026 by rules 7 and 8, from every counted invoice
  whatever month it was issued in, before credit notes.
- `credit_notes_usd`: the sum, in dollars (rule 12), of the credit notes applied in the months of Q1 2026, as a positive
  number.
- `monthly_revenue_usd`: for each month of Q1 2026, the revenue recognized in that month minus the credit notes applied
  in that month.
- `q1_revenue_usd`: the sum of the three monthly values.

## Worked examples

- A EUR invoice with net 20.50 in a month when one euro is worth 1.0100 dollars: 20.50 x 1.0100 = 20.7050, so its net
  USD is 20.71 (the half cent goes up).
- An annual invoice with net USD 1,000.00 issued in `2026-02`: 83.33 is recognized in each month from `2026-02` to
  `2026-12` (11 months), and 83.37 (= 1,000.00 - 11 x 83.33) in `2027-01`.
- An invoice issued in `2025-11` and a credit note for it issued on 2026-01-15: applied in `2025-11` (before the change
  in the changelog). A credit note for the same invoice issued on 2026-02-03 is applied in `2026-02`.
"""

AU_CHANGELOG = """# Changelog of revenue rules

## Credit note timing

- **From 2026-02-01 00:00 UTC:** a credit note is applied in the month of the credit note itself, that is the month of its
  own `issued_at` (UTC).
- **Before 2026-02-01 00:00 UTC:** a credit note was applied in the month of the invoice it credits.

A credit note is judged by its own `issued_at`, converted to UTC: one issued at or after 2026-02-01 00:00 UTC follows the
new rule, whatever the date of its invoice.

## Earlier entries

- 2025-09-01: the segment `internal` was added to `customers.csv`. (No rule changed.)
- 2025-03-10: `fx_rates.csv` has one rate for each month instead of one for each quarter; every row in this folder is
  monthly. (No rule changed.)
"""

# What each switch of the reference answer breaks. Each is a way to get the audit wrong, and the selftest shows that
# each changes at least one figure; a failed run is compared with them to say which known mistake its figures match.
AU_FLAGS = {
    "no_dedupe": "counts every row of a repeated invoice id",
    "dedupe_first": "keeps the first row of a repeated invoice id, not the last",
    "status_exact": "needs the status to be exactly 'paid', without trimming or case folding",
    "status_contains": "counts any status that contains 'paid' (unpaid, partially_paid)",
    "include_internal": "does not leave out internal customers",
    "include_test_list": "does not leave out the test accounts",
    "gross": "uses the amount with tax, not the net",
    "local_date": "takes the month from the date as written in issued_at, not from UTC",
    "fx_recognition_month": "converts each part of an annual invoice at the rate of the month it is recognized in",
    "round_late": "does not round each invoice or credit note: rounds only the totals",
    "round_even": "rounds an exact half cent to even, not up",
    "annual_not_spread": "recognizes an annual invoice all in its own month",
    "annual_no_remainder": "makes the 12 parts of an annual invoice equal, with no remainder in the last",
    "issued_in_quarter_only": "counts only the invoices issued in the quarter, not the earlier annual ones",
    "credit_always_own_month": "applies every credit note in its own month, missing the older rule",
    "credit_always_invoice_month": "applies every credit note in its invoice's month, missing the newer rule",
    "credit_local_cutoff": "judges the changelog date by the credit note's local time, not UTC",
    "credit_at_invoice_fx": "converts a credit note at the rate of its invoice's month",
    "credit_ignore_exclusions": "applies credit notes of invoices that do not count",
    "credit_spread": "spreads a credit note of an annual invoice over 12 months",
    "no_credits": "ignores the credit notes",
}


def _month_add(month, k):
    t = int(month[:4]) * 12 + int(month[5:7]) - 1 + k
    return "%04d-%02d" % (t // 12, t % 12 + 1)


def au_rows(files, name):
    return list(csv.DictReader(io.StringIO(files[name]), skipinitialspace=False))


def audit_reference(files, flags=()):
    """The audit's answer, worked out from the task's own files with exact decimals. Each flag in AU_FLAGS switches one
    rule off (a known mistake). Returns the answer as a dict of Decimals, in the shape the prompt asks for."""
    f = frozenset(flags)
    rnd = ROUND_HALF_EVEN if "round_even" in f else ROUND_HALF_UP

    def q(x):
        return x if "round_late" in f else x.quantize(AU_CENT, rounding=rnd)

    def fin(x):
        return x.quantize(AU_CENT, rounding=rnd)
    segment = dict((r["customer_id"], r["segment"]) for r in au_rows(files, "data/customers.csv"))
    tests = set()
    for line in files["data/test_accounts.txt"].splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            tests.add(line)
    rates = dict(((r["month"], r["currency"]), Decimal(r["usd_per_unit"])) for r in au_rows(files, "data/fx_rates.csv"))

    def rate(month, cur):
        return Decimal(1) if cur == "USD" else rates[(min(month, AU_MONTHS[-1]), cur)]

    def month_of(dt):
        d = dt.replace(tzinfo=None) if "local_date" in f else dt.astimezone(UTC)
        return "%04d-%02d" % (d.year, d.month)

    def build(row):
        """An invoice row as a dict with its month, net USD and recognition parts."""
        cur = row["currency"]
        net = Decimal(row["amount"]) if "gross" in f else Decimal(row["amount"]) - Decimal(row["tax"])
        month = month_of(datetime.fromisoformat(row["issued_at"]))
        annual = row["plan"] == "annual"
        usd = q(net * rate(month, cur))
        if not annual or "annual_not_spread" in f:
            parts = {month: usd}
        elif "fx_recognition_month" in f:
            parts = dict((_month_add(month, k), q(net / 12 * rate(_month_add(month, k), cur))) for k in range(12))
        else:
            share = q(usd / 12)
            parts = dict((_month_add(month, k), share) for k in range(11))
            parts[_month_add(month, 11)] = share if "annual_no_remainder" in f else usd - 11 * share
        return {"id": row["invoice_id"], "cust": row["customer_id"], "month": month, "cur": cur, "annual": annual,
                "net": net, "usd": usd, "parts": parts}

    rows = au_rows(files, "data/invoices.csv")
    if "no_dedupe" in f:
        used = rows
    else:
        pick = {}
        for r in rows:
            if "dedupe_first" in f:
                pick.setdefault(r["invoice_id"], r)
            else:
                pick[r["invoice_id"]] = r
        used = list(pick.values())

    def paid(status):
        if "status_exact" in f:
            return status == "paid"
        if "status_contains" in f:
            return "paid" in status.lower()
        return status.strip().lower() == "paid"

    def counts(r):
        c = r["customer_id"]
        return (paid(r["status"]) and ("include_internal" in f or segment.get(c) != "internal")
                and ("include_test_list" in f or c not in tests))
    counted = [build(r) for r in used if counts(r)]
    by_id = dict((i["id"], i) for i in counted)
    known = None
    recognized = dict((m, Decimal(0)) for m in AU_Q1)
    for i in counted:
        if "issued_in_quarter_only" in f and i["month"] not in AU_Q1:
            continue
        for m, v in i["parts"].items():
            if m in recognized:
                recognized[m] += v
    applied = dict((m, Decimal(0)) for m in AU_Q1)
    if "no_credits" not in f:
        if "credit_ignore_exclusions" in f:
            known = dict((r["invoice_id"], build(r)) for r in rows)
        for c in au_rows(files, "data/credit_notes.csv"):
            inv = by_id.get(c["invoice_id"])
            if inv is None and known is not None:
                inv = known.get(c["invoice_id"])
            if inv is None:
                continue
            dt = datetime.fromisoformat(c["issued_at"])
            if "credit_always_own_month" in f:
                new = True
            elif "credit_always_invoice_month" in f:
                new = False
            elif "credit_local_cutoff" in f:
                new = dt.replace(tzinfo=None) >= AU_CUTOVER.replace(tzinfo=None)
            else:
                new = dt.astimezone(UTC) >= AU_CUTOVER
            month = month_of(dt) if new else inv["month"]
            amount = Decimal(c["amount"])
            rate_month = inv["month"] if "credit_at_invoice_fx" in f else month
            usd = q(amount * rate(rate_month, inv["cur"]))
            if "credit_spread" in f and inv["annual"]:
                share = q(usd / 12)
                spread = dict((_month_add(month, k), share) for k in range(11))
                spread[_month_add(month, 11)] = usd - 11 * share
            else:
                spread = {month: usd}
            for m, v in spread.items():
                if m in applied:
                    applied[m] += v
    issued = [i for i in counted if i["month"] in AU_Q1]
    monthly = dict((m, fin(recognized[m] - applied[m])) for m in AU_Q1)
    return {"invoices_issued_counted": len(issued), "billed_net_usd": fin(sum((i["usd"] for i in issued), Decimal(0))),
            "recognized_usd": fin(sum(recognized.values(), Decimal(0))),
            "credit_notes_usd": fin(sum(applied.values(), Decimal(0))),
            "monthly_revenue_usd": monthly, "q1_revenue_usd": sum(monthly.values(), Decimal(0))}


def au_vector(ans):
    """The eight figures of an answer, in AU_FIELDS order (Decimals; a count is a Decimal too)."""
    m = ans["monthly_revenue_usd"]
    return [Decimal(ans["invoices_issued_counted"]), ans["billed_net_usd"], ans["recognized_usd"],
            ans["credit_notes_usd"], m["2026-01"], m["2026-02"], m["2026-03"], ans["q1_revenue_usd"]]


# ---- the data

AU_WORDS = ["Alder", "Birch", "Cedar", "Dune", "Ember", "Fjord", "Grove", "Harbor", "Iris", "Juniper", "Kestrel", "Lumen",
            "Maple", "Nimbus", "Orchard", "Pine", "Quill", "Ridge", "Summit", "Tundra", "Umber", "Vale", "Willow", "Xenon",
            "Yarrow", "Zephyr", "Atlas", "Beacon", "Cobalt", "Delta", "Eclipse", "Falcon", "Granite", "Horizon", "Indigo",
            "Jasper", "Keystone", "Lantern", "Meridian", "Nova", "Onyx", "Pioneer", "Quartz", "Raven"]
AU_THINGS = ["Labs", "Works", "Media", "Foods", "Freight", "Health", "Studio", "Systems", "Energy", "Retail", "Bank", "Cloud"]
AU_HOME = {"USD": [-300, -360, -480, -420], "EUR": [60, 120, 60], "GBP": [0, 60, 0], "JPY": [540]}


def _ts_text(dt):
    off = int(dt.utcoffset().total_seconds() // 60)
    return dt.strftime("%Y-%m-%dT%H:%M:%S") + "%s%02d:%02d" % ("+" if off >= 0 else "-", abs(off) // 60, abs(off) % 60)


def _units(cur, n):
    """n smallest units of a currency as a Decimal amount (cents; yen for JPY)."""
    return Decimal(n) if cur == "JPY" else Decimal(n) / 100


def _amount_text(cur, x):
    return "%d" % x if cur == "JPY" else "%.2f" % x


def _find_tie(rate, cur, rng, lo, hi, even=None):
    """A net amount whose value in dollars at `rate` is exactly half a cent over a whole number of cents, found from a
    random start between lo and hi (in smallest units). even: whether those whole cents are even (None: either)."""
    start = rng.randint(lo, hi)
    for k in range(200000):
        net = _units(cur, start + k)
        v = net * rate * 100
        if v % 1 != Decimal("0.5"):
            continue
        if even is not None and (int(v) % 2 == 0) != even:
            continue
        return net
    raise RuntimeError("no tie found")


def audit_files(seed=41, bulk=True):
    """(files, info): the audit task's data and documents. `info` names the planted cases, for the selftest.
    bulk=False leaves out the random filler (invoices drawn at random, and credit notes on random invoices): only the
    planted cases remain, a file set small enough to be worked out by hand (the no-tools task)."""
    rng = random.Random(seed)
    # exchange rates: a drifting rate for each month. A rate in units of 0.0001 (0.000001 for yen) that is a multiple of
    # 16 can never make an exact half cent, so those are nudged.
    rates, units = {}, {"EUR": 10620, "GBP": 12540, "JPY": 6790}
    for m in AU_MONTHS:
        for cur, unit, step, floor in (("EUR", Decimal("0.0001"), 140, 9000), ("GBP", Decimal("0.0001"), 130, 11000),
                                       ("JPY", Decimal("0.000001"), 90, 6000)):
            u = max(units[cur] + rng.randint(-step, step), floor)
            units[cur] = u + (1 if u % 16 == 0 else 0)
            rates[(m, cur)] = Decimal(units[cur]) * unit
    # customers: some internal, a few test accounts, each with a currency and a home time zone
    internal, tested = {7, 20, 38}, {14, 26, 32, 41}
    custs = []
    for i, w in enumerate(AU_WORDS):
        cur = rng.choices(["USD", "EUR", "GBP", "JPY"], weights=[4, 3, 2, 2])[0]
        seg = "internal" if i in internal else rng.choice(["enterprise", "smb", "smb"])
        custs.append({"id": "C%d" % (101 + i), "name": "%s %s" % (w, rng.choice(AU_THINGS)), "segment": seg, "cur": cur,
                      "off": rng.choice(AU_HOME[cur]),
                      "kind": "internal" if i in internal else ("test" if i in tested else "normal")})

    def pick(cur, kind):
        pool = [c for c in custs if c["kind"] == kind and c["cur"] == cur] or [c for c in custs if c["kind"] == kind]
        return rng.choice(pool)

    def smallest(cur):
        return Decimal(1) if cur == "JPY" else AU_CENT

    def tax_for(cur, net):
        t = net * rng.choice([Decimal(0), Decimal("0.05"), Decimal("0.08"), Decimal("0.10"), Decimal("0.20")])
        return t.quantize(smallest(cur), rounding=ROUND_HALF_UP)

    def draw_net(cur, annual):
        if cur == "JPY":
            return Decimal(rng.randint(150000, 6000000) if annual else rng.randint(10000, 700000))
        return Decimal(rng.randint(120000, 3600000) if annual else rng.randint(8000, 450000)) / 100

    def month_of(dt):
        u = dt.astimezone(UTC)
        return "%04d-%02d" % (u.year, u.month)

    def at(text):
        return datetime.fromisoformat(text)

    invoices = []

    def add(tag, dt, cur, plan="monthly", status="paid", net=None, kind="normal", dups=(), cust=None):
        """One invoice. net: an amount, None (random), ("tie", even) for an exact half cent in dollars, or ("usd12",) for
        dollars whose twelfth is an exact half cent."""
        c = cust or pick(cur, kind)
        if net is None:
            net = draw_net(cur, plan == "annual")
        elif net[0] == "tie":
            net = _find_tie(rates[(month_of(dt), cur)], cur, rng, 20000, 600000 if cur == "JPY" else 400000, even=net[1])
        elif net[0] == "usd12":
            n = rng.randint(100000, 3000000)
            net = _units("USD", n - n % 12 + 6)
        invoices.append({"tag": tag, "cust": c, "dt": dt, "cur": cur, "net": net, "tax": tax_for(cur, net), "status": status,
                         "plan": plan, "dups": list(dups)})

    # the bulk: invoices of any customer in the months before, in and after the quarter
    for lo, hi, n in [(datetime(2025, 1, 6, tzinfo=UTC), datetime(2025, 12, 31, tzinfo=UTC), 80),
                      (datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 3, 31, 23, 0, tzinfo=UTC), 105),
                      (datetime(2026, 4, 2, tzinfo=UTC), datetime(2026, 4, 24, tzinfo=UTC), 14)]:
        for _ in range(n if bulk else 0):
            c = rng.choice(custs)
            zone = timezone(timedelta(minutes=c["off"] if rng.random() < 0.85 else rng.choice([0, -300, 60, 540])))
            dt = (lo + timedelta(seconds=rng.randint(0, int((hi - lo).total_seconds())))).astimezone(zone)
            st = rng.choices(["paid", "open", "void", "refunded", "draft", "overdue", "Paid"],
                             weights=[78, 5, 4, 3, 3, 3, 4])[0]
            add("bulk", dt, c["cur"], "annual" if rng.random() < 0.25 else "monthly", st, cust=c)
    # planted: month boundaries (the UTC month is in the comment)
    add("b-mar31", at("2026-03-31T22:30:00-03:00"), "EUR")                      # 2026-04
    add("b-jan1", at("2026-01-01T01:00:00+05:30"), "GBP")                       # 2025-12
    add("b-jan31", at("2026-01-31T23:15:00-05:00"), "EUR")                      # 2026-02
    add("b-feb28", at("2026-02-28T20:00:00-08:00"), "USD")                      # 2026-03
    add("b-apr1", at("2026-04-01T00:30:00+09:00"), "JPY")                       # 2026-03
    add("b-ann-dec31", at("2025-12-31T23:00:00-02:00"), "EUR", "annual")        # 2026-01
    add("b-ann-apr30", at("2025-04-30T22:00:00-05:00"), "GBP", "annual")        # 2025-05
    add("b-first", at("2026-01-01T00:00:00+00:00"), "USD")                      # the first second of the quarter
    add("b-last", at("2026-03-31T23:59:59+00:00"), "USD")                       # the last second of the quarter
    add("b-next", at("2026-04-01T00:00:00+00:00"), "USD")                       # the first second after it
    # planted: annual invoices, wherever the twelfth part falls
    add("a-2025-01", at("2025-01-20T10:00:00+00:00"), "USD", "annual")          # all 12 parts in 2025
    add("a-2025-02", at("2025-02-10T10:00:00+00:00"), "USD", "annual")          # the 12th part is in 2026-01
    add("a-2025-03", at("2025-03-18T09:30:00+01:00"), "EUR", "annual")          # in 2026-02
    add("a-2025-04", at("2025-04-07T16:00:00+00:00"), "USD", "annual", net=("usd12",))   # in 2026-03; a half cent twelfth
    add("a-2025-05", at("2025-05-20T08:15:00+01:00"), "GBP", "annual")          # parts 9 to 11 in the quarter, the 12th after
    add("a-2025-08", at("2025-08-05T13:20:00+02:00"), "EUR", "annual", net=("tie", True))
    add("a-2025-09", at("2025-09-10T10:00:00+00:00"), "USD", "annual")          # credited in 2026-03
    add("a-2025-11", at("2025-11-12T12:00:00+09:00"), "JPY", "annual")
    add("a-2026-01", at("2026-01-09T14:00:00-05:00"), "USD", "annual", net=("usd12",))
    add("a-2026-02", at("2026-02-14T11:00:00+01:00"), "EUR", "annual")
    add("a-2026-03", at("2026-03-25T23:50:00+00:00"), "USD", "annual")
    # planted: exact half cents in the conversion
    add("t-jan-eur", at("2026-01-14T10:00:00+01:00"), "EUR", net=("tie", True))
    add("t-feb-gbp", at("2026-02-11T09:00:00+00:00"), "GBP", net=("tie", True))
    add("t-mar-jpy", at("2026-03-09T09:00:00+09:00"), "JPY", net=("tie", False))
    add("t-mar-eur", at("2026-03-18T15:00:00+01:00"), "EUR", net=("tie", True))
    add("t-jan-jpy", at("2026-01-22T10:00:00+09:00"), "JPY", net=("tie", True))
    # planted: spellings of the status, and statuses that are not paid
    add("s-Paid", at("2026-01-07T10:00:00-05:00"), "USD", status="Paid")
    add("s-PAID", at("2026-02-05T10:00:00+00:00"), "EUR", status="PAID")
    add("s-lead", at("2026-02-24T10:00:00+00:00"), "USD", status=" paid")
    add("s-trail", at("2026-03-04T10:00:00+01:00"), "GBP", status="paid ")
    add("s-unpaid1", at("2026-01-19T10:00:00+00:00"), "USD", status="unpaid")
    add("s-unpaid2", at("2026-03-12T10:00:00+00:00"), "EUR", status="unpaid")
    add("s-partial1", at("2026-02-17T10:00:00-05:00"), "USD", status="partially_paid")
    add("s-partial2", at("2026-03-20T10:00:00+00:00"), "GBP", status="partially_paid")
    add("s-refunded", at("2026-02-09T10:00:00+00:00"), "USD", status="refunded")
    add("s-void", at("2026-03-03T10:00:00+00:00"), "EUR", status="void")
    add("s-open", at("2026-01-30T10:00:00+00:00"), "USD", status="open")
    # planted: internal customers and test accounts
    add("x-int1", at("2026-01-20T10:00:00+00:00"), "USD", kind="internal")
    add("x-int2", at("2026-02-18T10:00:00+01:00"), "EUR", kind="internal")
    add("x-int3", at("2026-03-11T10:00:00+00:00"), "GBP", kind="internal")
    add("x-test1", at("2026-01-26T10:00:00+00:00"), "USD", kind="test")
    add("x-test2", at("2026-02-23T10:00:00+09:00"), "JPY", kind="test")
    add("x-test3", at("2026-03-16T10:00:00+00:00"), "EUR", kind="test")
    # planted: invoice ids that come back, each correction after the row it corrects
    add("d1", at("2026-01-12T10:00:00+00:00"), "USD", status="open", dups=[{"status": "paid"}])
    add("d2", at("2026-02-12T10:00:00+01:00"), "EUR", dups=[{"status": "void"}])
    add("d3", at("2026-03-13T10:00:00+00:00"), "GBP", dups=[{}])
    add("d4", at("2026-02-19T10:00:00-05:00"), "USD", dups=[{"net_factor": Decimal("0.8")}])
    add("d5", at("2026-03-30T10:00:00+00:00"), "USD", dups=[{"dt": at("2026-04-02T09:00:00+00:00")}])
    add("d6", at("2026-01-28T10:00:00+00:00"), "EUR", status="draft", dups=[{"status": "open"}, {"status": " Paid "}])
    add("d7", at("2026-02-02T10:00:00+00:00"), "USD", status="void", dups=[{"status": "paid"}])
    add("d8", at("2026-03-06T10:00:00+00:00"), "EUR", dups=[{"status": "void"}])
    # planted: invoices that credit notes are written for
    add("c-dec25-usd", at("2025-12-12T10:00:00+00:00"), "USD")
    add("c-nov25-eur", at("2025-11-20T10:00:00+01:00"), "EUR")
    add("c-dec25-gbp", at("2025-12-03T10:00:00+00:00"), "GBP")
    add("c-feb26-eur", at("2026-02-16T10:00:00+01:00"), "EUR")
    add("c-feb26-usd", at("2026-02-10T10:00:00-05:00"), "USD")
    add("c-sep25-old", at("2025-09-15T10:00:00+00:00"), "USD")
    # ids follow the instants; the corrections go to the end of the file, ids in any order, each id's in the order made
    invoices.sort(key=lambda i: i["dt"].astimezone(UTC))
    for n, i in enumerate(invoices):
        i["id"] = "INV-%05d" % (10001 + n)
    by_tag = dict((i["tag"], i) for i in invoices if i["tag"] != "bulk")

    def row(i, o):
        net, tax = i["net"], i["tax"]
        if "net_factor" in o:
            net, tax = (x * o["net_factor"] for x in (net, tax))
            net, tax = (x.quantize(smallest(i["cur"]), rounding=ROUND_HALF_UP) for x in (net, tax))
        return [i["id"], i["cust"]["id"], _ts_text(o.get("dt", i["dt"])), i["cur"], _amount_text(i["cur"], net + tax),
                _amount_text(i["cur"], tax), o.get("status", i["status"]), i["plan"]]
    main = [row(i, {}) for i in invoices]
    corrected = [i for i in invoices if i["dups"]]
    rng.shuffle(corrected)
    fixes = []
    for i in corrected:
        now = {}
        for d in i["dups"]:
            now = dict(now, **d)
            fixes.append(row(i, now))
    # credit notes
    credits = []

    def credit(tag, text, frac=None, amount=None, inv_id=None):
        i = by_tag[tag] if tag else None
        dt = at(text)
        cur = i["cur"] if i else "EUR"
        if amount is None:
            amount = (i["net"] * Decimal(str(frac))).quantize(smallest(cur), rounding=ROUND_HALF_UP)
        elif isinstance(amount, tuple):   # an exact half cent at the rate of the month it will be applied in
            hi = int(i["net"] * Decimal("0.5")) if cur == "JPY" else int(i["net"] * 50)
            amount = _find_tie(rates[(month_of(dt), cur)], cur, rng, 1000, max(hi, 1100), even=amount[1])
        credits.append({"dt": dt, "inv": inv_id or i["id"], "amount": amount, "cur": cur, "tag": tag})

    credit("c-dec25-usd", "2026-01-25T09:00:00+00:00", 0.4)         # before the change: 2025-12, so no effect in the quarter
    credit("c-nov25-eur", "2026-02-14T10:00:00+01:00", 0.3)         # after it: its own month, 2026-02
    credit("c-dec25-gbp", "2026-01-31T23:30:00-05:00", 0.25)        # 2026-02-01 04:30 UTC: the new rule, 2026-02
    credit("t-jan-eur", "2026-03-10T10:00:00+00:00", 0.5)           # a January invoice credited in March
    credit("c-feb26-usd", "2026-02-20T10:00:00-05:00", 0.2)
    credit("c-feb26-eur", "2026-03-22T10:00:00+01:00", 0.35)
    credit("s-void", "2026-03-15T10:00:00+00:00", 0.5)              # a void invoice: ignored
    credit("x-int2", "2026-03-02T10:00:00+00:00", 0.5)              # an internal customer: ignored
    credit("x-test3", "2026-03-20T10:00:00+00:00", 0.5)             # a test account: ignored
    credit(None, "2026-02-27T10:00:00+00:00", amount=Decimal("125.00"), inv_id="INV-99999")   # no such invoice: ignored
    credit("a-2025-09", "2026-03-05T10:00:00+00:00", 0.3)           # an annual invoice: once, in 2026-03
    credit("d7", "2026-02-25T10:00:00+00:00", 0.5)                  # void, then paid: counts
    credit("d8", "2026-03-09T10:00:00+00:00", 0.5)                  # paid, then void: ignored
    credit("t-jan-jpy", "2026-03-12T10:00:00+09:00", amount=("tie", True))   # an exact half cent at March's rate
    credit("c-sep25-old", "2025-10-10T10:00:00+00:00", 0.2)         # 2025: no effect in the quarter
    credit("a-2026-02", "2026-03-18T10:00:00+00:00", 0.1)
    credit("s-Paid", "2026-01-20T10:00:00+00:00", 0.1)
    pool = [i for i in invoices if i["tag"] == "bulk" and i["status"] in ("paid", "Paid") and i["cust"]["kind"] == "normal"
            and "2025-11" <= month_of(i["dt"]) <= "2026-03"]
    for i in rng.sample(pool, 9 if bulk else 0):   # and a few more, on invoices picked at random
        later = i["dt"].astimezone(UTC) + timedelta(days=rng.randint(1, 70), hours=rng.randint(0, 20))
        frac = Decimal("0.15") + Decimal("0.05") * rng.randint(0, 6)
        credits.append({"dt": later.astimezone(i["dt"].tzinfo), "inv": i["id"], "cur": i["cur"], "tag": None,
                        "amount": (i["net"] * frac).quantize(smallest(i["cur"]), rounding=ROUND_HALF_UP)})
    credits.sort(key=lambda c: c["dt"].astimezone(UTC))
    crows = [["CN-%04d" % (5001 + n), c["inv"], _ts_text(c["dt"]), _amount_text(c["cur"], c["amount"])]
             for n, c in enumerate(credits)]

    def table(head, rows):
        out = io.StringIO()
        w = csv.writer(out, lineterminator="\n")
        w.writerow(head)
        w.writerows(rows)
        return out.getvalue()
    files = {
        "data/invoices.csv": table(["invoice_id", "customer_id", "issued_at", "currency", "amount", "tax", "status", "plan"],
                                   main + fixes),
        "data/credit_notes.csv": table(["credit_id", "invoice_id", "issued_at", "amount"], crows),
        "data/customers.csv": table(["customer_id", "name", "segment"], [[c["id"], c["name"], c["segment"]] for c in custs]),
        "data/test_accounts.txt": "# test accounts: never real revenue\n" + "\n".join(
            c["id"] for c in custs if c["kind"] == "test") + "\n\n",
        "data/fx_rates.csv": table(["month", "currency", "usd_per_unit"],
                                   [[m, cur, "%s" % rates[(m, cur)]] for m in AU_MONTHS for cur in ("EUR", "GBP", "JPY")]),
        "docs/DATA_DICTIONARY.md": AU_DICTIONARY, "docs/CHANGELOG.md": AU_CHANGELOG}
    info = {"invoices": dict((t, i["id"]) for t, i in by_tag.items()),
            "credits": dict((c["tag"], r[0]) for c, r in zip(credits, crows) if c["tag"]),
            "invoice_rows": len(main) + len(fixes), "credit_rows": len(crows)}
    return files, info


# ---- the grader: eight figures, each checked on its own, and the mistake that the figures match

def _num(v):
    """A figure as a Decimal, from a number or a text such as "$1,234.50"; None if it is not a finite number."""
    if isinstance(v, bool) or v is None:
        return None
    try:
        d = Decimal(str(v)) if isinstance(v, (int, float)) else Decimal(v.strip().replace("$", "").replace(",", "").replace(" ", ""))
    except (InvalidOperation, AttributeError):
        return None
    return d if d.is_finite() else None


def _inside(o):
    """The objects nested in a JSON value, outer ones first (an answer a model wrapped in another object)."""
    for v in (o.values() if isinstance(o, dict) else o if isinstance(o, list) else ()):
        if isinstance(v, dict):
            yield v
        for x in _inside(v):
            yield x


def _answer_object(text, has):
    """The last JSON object of a reply for which has(object) is true; if no top-level object is, the last one nested
    inside another (`{"answer": {...}}`); None if there is none."""
    objs = list(s2.json_objects(text))
    found = [o for o in objs if has(o)] or [n for o in objs for n in _inside(o) if has(n)]
    return found[-1] if found else None


def au_parse(text):
    """The answer in a reply as eight Decimals in AU_FIELDS order (None for a figure that is missing or is not a
    number), or None if the reply holds no answer. The last JSON object that has an answer's fields is the answer;
    if no top-level object has them, the last one nested inside another object (`{"answer": {...}}`) is."""
    o = _answer_object(text, lambda o: any(k in o for k in ("q1_revenue_usd", "monthly_revenue_usd", "recognized_usd")))
    if o is None:
        return None
    m = o.get("monthly_revenue_usd") if isinstance(o.get("monthly_revenue_usd"), dict) else {}
    return [_num(v) for v in (o.get("invoices_issued_counted"), o.get("billed_net_usd"), o.get("recognized_usd"),
                              o.get("credit_notes_usd"), m.get("2026-01"), m.get("2026-02"), m.get("2026-03"),
                              o.get("q1_revenue_usd"))]


def au_close(got, want, whole=False):
    if got is None:
        return False
    return got == want and got == got.to_integral_value() if whole else abs(got - want) < Decimal("0.005")


def make_grade_audit(files):
    """The grader of the audit task: (passed, checks, note), the checks being AU_CHECKS."""
    want = au_vector(audit_reference(files))
    known = {}

    def vec(flags):
        key = tuple(sorted(flags))
        if key not in known:
            known[key] = au_vector(audit_reference(files, flags))
        return known[key]

    def matches(v, got):
        return all(au_close(g, x, i == 0) for i, (g, x) in enumerate(zip(got, v)))

    def diagnose(got):
        names = list(AU_FLAGS)
        for k in (1, 2):
            hits = []
            for i, a in enumerate(names):
                for b in ([None] if k == 1 else names[i + 1:]):
                    if matches(vec([a] if b is None else [a, b]), got):
                        hits.append([a] if b is None else [a, b])
            if hits:
                return "its figures match this mistake: " + "; and ".join(AU_FLAGS[n] for n in hits[0]) + (
                    " (or %d other combination(s) with the same figures)" % (len(hits) - 1) if len(hits) > 1 else "")
        return None

    def grade(root, text):
        checks = dict((k, False) for k in AU_CHECKS)
        try:
            got = au_parse(text)
            if got is None:
                return False, checks, "the reply holds no JSON answer"
            checks["answer_found"] = True
            for i, name in enumerate(AU_FIELDS):
                checks[name] = au_close(got[i], want[i], i == 0)
            bad = [n for n in AU_FIELDS if not checks[n]]
            if not bad:
                return True, checks, ""
            note = "%d of %d figures right; wrong or missing: %s" % (len(AU_FIELDS) - len(bad), len(AU_FIELDS), ", ".join(bad))
            if all(g is not None for g in got):
                why = diagnose(got)
                if why:
                    note += "; " + why
            return False, checks, note
        except Exception as e:   # a grader never takes the run's measurements down with it
            return False, checks, "grader error: %s: %s" % (type(e).__name__, e)
    return grade


# ================================================================== the same three levels without tools
#
# Levels 4, 5 and 6 with every file pasted into the prompt and no tools at all: the model works the answer out by
# reasoning (levels 4 and 6) or returns the corrected files in its reply (level 5). The data, the documents, the hidden
# checks and the way the answer is graded are those of the tool versions (level 4 on its planted cases only, so that it
# can be done by hand), so a difference between a task and its no-tools version is the tools.

def pasted(files, order):
    """Files as text for a prompt, each under a line `===== path =====`, in the order given."""
    return "\n".join("===== %s =====\n%s" % (path, files[path] if files[path].endswith("\n") else files[path] + "\n")
                     for path in order)


AU_NT_PROMPT = ("Audit the revenue of Q1 2026 (January to March 2026, UTC) from the finance team's definitions and the "
                "data below. You have no tools: do it by reasoning. Work out the figures below exactly, to the cent, "
                "applying every rule the documents give. Reply with one JSON object, and nothing else that looks like "
                "JSON, with these fields: invoices_issued_counted (an integer), billed_net_usd, recognized_usd, "
                "credit_notes_usd, monthly_revenue_usd (an object with the keys \"2026-01\", \"2026-02\" and "
                "\"2026-03\") and q1_revenue_usd. Money figures are US dollars, as numbers.\n\n"
                "Each file below starts with a line giving its path; the documents name the data files by these "
                "paths.\n\n")
AU_NT_ORDER = ["docs/DATA_DICTIONARY.md", "docs/CHANGELOG.md", "data/invoices.csv", "data/credit_notes.csv",
               "data/customers.csv", "data/test_accounts.txt", "data/fx_rates.csv"]


def audit_prompt_notools(files):
    return AU_NT_PROMPT + pasted(files, AU_NT_ORDER) + "\nNow work out the figures and reply with the JSON object."


BL_NT_ORDER = ["README.md", "invoicekit/__init__.py", "invoicekit/money.py", "invoicekit/dates.py", "invoicekit/fees.py",
               "invoicekit/report.py", "test_visible.py"]
BL_NT_PROMPT = ("The Python package invoicekit has bugs. README.md, below, is its specification: make every function "
                "behave as the README says for every valid input, not only for the inputs in test_visible.py (also "
                "below; it does not cover everything). Hidden checks test each documented behaviour. You have no tools "
                "and cannot run anything: find the bugs by reading the code against the README, and check your fixes by "
                "reasoning. Do not change README.md or test_visible.py, and keep the function names and parameters. "
                "Reply with the complete new contents of every source file you change, and of no other, each in its own "
                "fenced code block whose first line is a comment naming the file, for example `# file: "
                "invoicekit/money.py`.\n\nEach file below starts with a line giving its path.\n\n")


def bl_prompt_notools(files):
    return BL_NT_PROMPT + pasted(files, BL_NT_ORDER) + "\nNow find the bugs and reply with the corrected files."


_BL_NAMES = {"__init__.py": "invoicekit/__init__.py", "money.py": "invoicekit/money.py", "dates.py": "invoicekit/dates.py",
             "fees.py": "invoicekit/fees.py", "report.py": "invoicekit/report.py", "README.md": "README.md",
             "test_visible.py": "test_visible.py"}
_BL_NAME = re.compile(r"(?<![A-Za-z0-9_])(__init__\.py|money\.py|dates\.py|fees\.py|report\.py|README\.md|test_visible\.py)")
_BL_LABEL = re.compile(r"^#+\s*[-=*`'\"\s]*(?:(?:file|path|filename)\s*[:=]\s*)?[`'\"]?([\w./\\-]+)[`'\"]?[-=*`'\"\s]*(?:\(.*\))?\s*$",
                       re.I)
_BL_FENCE = re.compile(r"^\s*(`{3,}|~{3,})[^`]*$")


def _bl_path(text):
    """The task file a piece of text names (by path or file name); the last one named, or None."""
    hits = _BL_NAME.findall(text)
    return _BL_NAMES[hits[-1]] if hits else None


def bl_blocks(text):
    """The fenced code blocks of a reply: [(path or None, code)]. A block belongs to the file named on its first line
    (a comment such as `# file: invoicekit/money.py`, which is dropped from the code) or else to the file named in the
    lines of text just before it."""
    lines = (text or "").splitlines()
    blocks, before, i = [], [], 0
    while i < len(lines):
        m = _BL_FENCE.match(lines[i])
        if not m:
            if lines[i].strip():
                before.append(lines[i])
            i += 1
            continue
        fence, body, i = m.group(1), [], i + 1
        close = re.compile(r"^\s*%s{%d,}\s*$" % (re.escape(fence[0]), len(fence)))
        while i < len(lines) and not close.match(lines[i]):
            body.append(lines[i])
            i += 1
        i += 1   # past the closing fence (or the end of a reply that stopped inside a block)
        path = None
        first = next((k for k, ln in enumerate(body) if ln.strip()), None)
        if first is not None:
            lab = _BL_LABEL.match(body[first].strip())
            if lab and body[first].lstrip().startswith("#") and _bl_path(lab.group(1)):
                path = _bl_path(lab.group(1))
                del body[first]
        if path is None:
            for ln in reversed(before[-3:]):
                path = _bl_path(ln)
                if path:
                    break
        blocks.append((path, "\n".join(body) + "\n"))
        before = []
    return blocks


def grade_bugfix_library_notools(root, text):
    """(passed, checks, note): the reply's files are put over the task's buggy package, and the package is graded by the
    checks of bugfix-library. Blocks for README.md and test_visible.py are ignored (the grader keeps its own copies)."""
    work = tempfile.mkdtemp(prefix="tbr-nt-")
    try:
        task = os.path.join(work, "task")
        files = bl_files()
        blocks = bl_blocks(text)
        put, ignored, unnamed = {}, [], 0
        for path, code in blocks:
            if path is None:
                unnamed += 1
            elif path in ("README.md", "test_visible.py"):
                ignored.append(path)
            else:
                put[path] = code
        notes = []
        for path, code in put.items():
            had = re.findall(r"^(?:def|class)\s+(\w+)", files[path], re.M)
            has = set(re.findall(r"^(?:def|class)\s+(\w+)", code, re.M))
            lack = [n for n in had if n not in has]
            if lack:
                notes.append("the reply's %s lacks %s" % (path, ", ".join(lack[:4])))
        files.update(put)
        for rel, body in files.items():
            fp = os.path.join(task, rel)
            os.makedirs(os.path.dirname(fp), exist_ok=True)
            with open(fp, "w", encoding="utf-8") as f:
                f.write(body)
        passed, checks, note = grade_bugfix_library(task, text)
        if not put:
            notes.insert(0, "the reply holds no file block that names a source file, so the package is unchanged")
        if unnamed:
            notes.append("%d code block(s) without a file name were ignored" % unnamed)
        if ignored:
            notes.append("a block for %s was ignored" % " and ".join(sorted(set(ignored))))
        return passed, checks, "; ".join(x for x in notes + [note] if x)[:500]
    except Exception as e:   # a grader never takes the run's measurements down with it
        return False, dict((k, False) for k in BL_CHECKS), "grader error: %s: %s" % (type(e).__name__, e)
    finally:
        shutil.rmtree(work, ignore_errors=True)


CM_REGIONS = ["north", "south", "west"]
CM_CHECKS = ["answer_found"] + CM_REGIONS
CM_NT_PROMPT = ("Below are the three CSV files that were in data/ (north.csv, south.csv and west.csv; columns "
                "date,sku,units,price). Clean them: drop rows whose units field is empty; some prices have spaces "
                "around them. Then work out each region's revenue (units times price, summed over the rows that "
                "remain). You have no tools: do it by reasoning. Reply with one JSON object, and nothing else that "
                "looks like JSON, that maps each region (the file name without .csv) to its revenue, rounded to "
                "cents.\n\nEach file below starts with a line giving its path.\n\n")
CM_NT_ORDER = ["data/north.csv", "data/south.csv", "data/west.csv"]


def csv_prompt_notools(files):
    return CM_NT_PROMPT + pasted(files, CM_NT_ORDER) + "\nNow work out the revenue of each region and reply with the JSON object."


def cm_truth(files):
    """Each region's revenue in dollars, worked out from the text of its CSV file (not from the generator's own sums)."""
    out = {}
    for reg in CM_REGIONS:
        cents = 0
        for r in csv.DictReader(io.StringIO(files["data/%s.csv" % reg])):
            if (r["units"] or "").strip() == "":
                continue
            cents += int(r["units"]) * int(Decimal(r["price"].strip()) * 100)
        out[reg] = Decimal(cents) / 100
    return out


def _region(key):
    """A key of the answer as a region name: lower case, without a folder or a .csv."""
    k = str(key).strip().lower().replace("\\", "/").split("/")[-1]
    return k[:-4] if k.endswith(".csv") else k


def cm_parse(text):
    """{region: Decimal or None} from the last JSON object that names a region, or None if the reply has no such object."""
    o = _answer_object(text, lambda o: any(_region(k) in CM_REGIONS for k in o))
    if o is None:
        return None
    return dict((_region(k), _num(v)) for k, v in o.items() if _region(k) in CM_REGIONS)


def make_grade_csv(files):
    """The grader of the no-tools csv task: (passed, checks, note), the checks being CM_CHECKS."""
    want = cm_truth(files)

    def grade(root, text):
        checks = dict((k, False) for k in CM_CHECKS)
        try:
            got = cm_parse(text)
            if got is None:
                return False, checks, "the reply holds no JSON answer"
            checks["answer_found"] = True
            bad = []
            for reg in CM_REGIONS:
                g = got.get(reg)
                checks[reg] = g is not None and abs(g - want[reg]) < Decimal("0.005")
                if not checks[reg]:
                    bad.append("%s (missing)" % reg if g is None else "%s (%s%s)" % (reg, "+" if g > want[reg] else "-", abs(g - want[reg])))
            if not bad:
                return True, checks, ""
            return False, checks, "%d of %d regions right; wrong or missing: %s" % (len(CM_REGIONS) - len(bad), len(CM_REGIONS), ", ".join(bad))
        except Exception as e:   # a grader never takes the run's measurements down with it
            return False, checks, "grader error: %s: %s" % (type(e).__name__, e)
    return grade


# ================================================================== the two tasks

def tasks(csv_files=None):
    """name -> task, in the shape evaluator.bench_tasks() uses. All are `spare` (not in `--tasks all`). The two tool
    tasks name the task they `replaces` in the ladder (`--tasks ladder2`); the no-tools tasks name the task they are the
    version of (`notools_of`, `--tasks notools`). The no-tools version of csv-merge needs that task's files
    (`csv_files`, from evaluator.py). A grader returns (passed, checks, note)."""
    files, _info = audit_files()
    out = {}
    out["definition-audit"] = {
        "level": 4, "spare": True, "replaces": "definition", "prompt": AU_PROMPT, "files": files, "allow": AUDIT_TOOLS,
        "grade": make_grade_audit(files),
        "kind": "checked: audit a quarter of revenue from invoices, credit notes and rates under a data dictionary and a "
                "changelog; eight figures exact to the cent"}
    out["bugfix-library"] = {
        "level": 5, "spare": True, "replaces": "bugfix", "prompt": BL_PROMPT, "files": bl_files(), "allow": TOOLS,
        "grade": grade_bugfix_library, "checks_on_error": True,
        "kind": "checked: fix eleven seeded bugs in a small package from its README (two show in the visible tests); "
                "fourteen hidden checks"}
    small, _info = audit_files(bulk=False)
    # level 4 of this task is MEASURED (v3-cal-1: Haiku low 1/3, Sonnet medium 3/3): it separates the two settings
    out["definition-audit-notools"] = {
        "level": 4, "spare": True, "notools_of": "definition-audit", "prompt": audit_prompt_notools(small), "files": {},
        "allow": None, "grade": make_grade_audit(small),
        "kind": "checked, no tools: the audit of definition-audit on its planted cases only (66 invoice rows, 17 credit "
                "notes), all pasted into the prompt; eight figures exact to the cent"}
    # level 5 of this task is MEASURED (v3-cal-1: Haiku low 2/3, Sonnet medium 3/3, one check apart): it separates, narrowly
    out["bugfix-library-notools"] = {
        "level": 5, "spare": True, "notools_of": "bugfix-library", "prompt": bl_prompt_notools(bl_files()), "files": {},
        "allow": None, "grade": grade_bugfix_library_notools,
        "kind": "checked, no tools: the package of bugfix-library pasted into the prompt, the fixed files returned in the "
                "reply; the same fourteen hidden checks"}
    if csv_files:
        out["csv-merge-notools"] = {
            "level": 6, "spare": True, "notools_of": "csv-merge", "prompt": csv_prompt_notools(csv_files), "files": {},
            "allow": None, "grade": make_grade_csv(csv_files),
            "kind": "checked, no tools: the three csv-merge files pasted into the prompt, each region's revenue worked "
                    "out by hand; three figures exact to the cent"}
    for t in out.values():
        t["suite"] = SUITE
    return out




if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--group":
        _harness(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        print(__doc__)
