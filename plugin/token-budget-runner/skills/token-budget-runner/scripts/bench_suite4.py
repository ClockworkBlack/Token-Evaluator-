#!/usr/bin/env python3
"""Benchmark suite v4 for `evaluator.py bench`: the three suite v3 tasks that did not separate Haiku at low effort from
Sonnet at medium effort, made again, bigger and more structured. Python 3.8+, stdlib only.

  level 4  definition-audit-v4     the revenue audit of definition-audit with about 2.5 times the rows and credit notes,
                                   five more rules in the dictionary and changelog (small invoices, quarterly plans, a cap
                                   on the credit notes of one invoice, credit notes of zero or less, a date from which test
                                   accounts are left out), and twelve more known mistakes; the same eight figures
  level 5  bugfix-library-v4      the package of bugfix-library with seven more functions in four more files and
                                   seven more seeded bugs (eighteen in all, two shown by the visible tests); twenty-one checks
  level 6  csv-merge-notools-v4    three CSV files of about 180 rows each (no tools: pasted into the prompt), six regions
                                   in a column of each file, more rows with no units and more padded prices; six totals

Why: in the suite v3 probe (calibration/v3-cal-1, MEASURED) Haiku at low effort and Sonnet at medium effort passed
definition-audit, bugfix-library and csv-merge-notools in every run, so those three did not separate them; the two other
v3 tasks (the no-tools audit and the no-tools bugfix) did. A task that is passed by both settings every time, or by neither
ever, is re-made under a new suite name and its old hash stays (RESULTS and EXPANSION-SPEC section 15).

Difficulty comes from SIZE and STRUCTURE only, never from wording: the prompts of the three tasks are the words of their v3
versions (the audit and the library task) or the same rules at a larger size (the CSV task), and every behaviour that is
graded is written in the task's own documents. The rules of bench_suite3 hold here as they do there:
  * every seeded bug and every planted rule is shown to matter by the offline selftest (selftest_bench3.py): a package with
    only that bug fails exactly its check, a reference with only that rule broken changes at least one figure;
  * any correct way to fix a bug or work out a figure passes: the graders test behaviour, never code text;
  * the reference answers are worked out twice, in two different ways, and agree.

The sizes (and so the levels, 4, 5 and 6) are ESTIMATED until the probe v3-cal-2 has run them; the sizes were fixed here,
before any model saw the tasks, and nothing is tuned on a model's answers. The three tasks are `spare` (not in `--tasks
all`); each names the v3 task it re-makes in `remake_of`. Nothing in bench_suite3.py is changed, and its hashes are too."""
import csv
import io
import json
import os
import random
import re
import shutil
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bench_suite3 as s3  # noqa: E402

SUITE = "v4"
UTC = timezone.utc
TOOLS = s3.TOOLS
AUDIT_TOOLS = s3.AUDIT_TOOLS


# ================================================================== level 5: bugfix-library-v4
#
# The package of bugfix-library (money, dates, fees, report: unchanged, with its eleven bugs) and four more modules with
# seven more functions. The seven new bugs are each in a module of their own function and none of the new functions calls
# an old one, so a package with one bug fails exactly one check.

BL4_README_MORE = """
## invoicekit/terms.py

### `parse_terms(text) -> int`

Turns payment terms into a number of days. The text may have whitespace around it and any capital letters. It is either
`net` followed by optional spaces and a whole number written in digits (`Net 30`, `NET30`, `net   007`), which is that
number of days, or the three words `due on receipt`, each separated from the next by one space, which is 0 days. Any other
text raises `ValueError` (for instance `""`, `"net"`, `"net 3.5"`, `"net -5"`, `"30"`, `"net thirty"`, `"due on  receipt"`).

### `age_bucket(days_overdue) -> str`

The ageing bucket of a balance that is `days_overdue` days past its due date: `"current"` for 0 days or fewer, `"1-30"`
for 1 to 30 days, `"31-60"` for 31 to 60, `"61-90"` for 61 to 90, and `"90+"` for 91 days or more.

## invoicekit/amounts.py

### `prorate(cents, used_days, period_days) -> int`

The share of `cents` for `used_days` days of a period of `period_days` days: `cents * used_days / period_days`, exact,
rounded to a whole cent, an exact half cent going away from zero (2.5 gives 3 and -2.5 gives -3). Raises `ValueError`
if `period_days` is less than 1, or `used_days` is below 0 or above `period_days`.

### `tax(cents, bps) -> int`

The tax on `cents` at `bps` basis points (a rate of `bps / 10000`, with `bps` a non-negative integer): exact, rounded to
a whole cent, an exact half cent going away from zero, for a negative amount (a credit) as for a positive one: the tax
of `-cents` is the negative of the tax of `cents`.

## invoicekit/periods.py

### `quarter_key(day) -> str`

The calendar quarter of a date as `YYYY-Qn`: January to March is `Q1`, April to June `Q2`, July to September `Q3` and
October to December `Q4`. Example: `date(2026, 3, 31)` is `"2026-Q1"`.

### `end_of_month(day) -> date`

The last day of the month that `day` is in. February has 29 days in a leap year and 28 in any other year; a year is a leap
year if 4 divides it, except that a year 100 divides is one only if 400 divides it too (2000 and 2024 are, 1900 and 2100
are not).

## invoicekit/ranking.py

### `top_customers(invoices, n) -> list`

The customers with the highest totals, as `(customer, total)` tuples, from the invoices in the same form as `summarize`
takes: the first `n` customers, the highest total first and customers with the same total in alphabetical order of name.
A customer whose total is 0 or less is never listed, so the list can be shorter than `n`; an `n` of 0 gives `[]`; an `n` larger
than the number of customers listed gives all of them; a negative `n` raises `ValueError`. The invoices are not changed.
"""

BL4_README = s3.BL_README + BL4_README_MORE

BL4_INIT = '''"""invoicekit: small helpers for invoices (see README.md)."""
from .money import parse_money, format_money, allocate
from .dates import is_business_day, add_business_days, due_date
from .fees import late_fee
from .report import month_key, summarize, monthly_totals
from .terms import parse_terms, age_bucket
from .amounts import prorate, tax
from .periods import quarter_key, end_of_month
from .ranking import top_customers

__all__ = ["parse_money", "format_money", "allocate", "is_business_day", "add_business_days", "due_date",
           "late_fee", "month_key", "summarize", "monthly_totals", "parse_terms", "age_bucket", "prorate", "tax",
           "quarter_key", "end_of_month", "top_customers"]
'''

BL4_TERMS = '''"""Payment terms and ageing."""
import re


def parse_terms(text):
    """Payment terms to a number of days (see README.md)."""
    s = text.strip().lower()
    if s == "due on receipt":
        return 0
    m = re.fullmatch(r"net\\s*([0-9]+)", s)
    if m is None:
        raise ValueError("not payment terms: %r" % (text,))
    return int(m.group(1))


def age_bucket(days_overdue):
    """The ageing bucket of a balance (see README.md)."""
    if days_overdue <= 0:
        return "current"
    if days_overdue <= 30:
        return "1-30"
    if days_overdue <= 60:
        return "31-60"
    if days_overdue <= 90:
        return "61-90"
    return "90+"
'''

BL4_AMOUNTS = '''"""Prorating and tax."""
from fractions import Fraction


def prorate(cents, used_days, period_days):
    """The share of an amount for used_days of a period (see README.md)."""
    if period_days < 1 or used_days < 0 or used_days > period_days:
        raise ValueError("used_days must be from 0 to period_days, and period_days at least 1")
    exact = Fraction(abs(cents) * used_days, period_days)
    part = int(exact + Fraction(1, 2))
    return part if cents >= 0 else -part


def tax(cents, bps):
    """The tax in cents on an amount at a rate in basis points (see README.md)."""
    x = Fraction(abs(cents) * bps, 10000)
    part = (2 * x.numerator + x.denominator) // (2 * x.denominator)
    return part if cents >= 0 else -part
'''

BL4_PERIODS = '''"""Calendar helpers."""
from datetime import date


def quarter_key(day):
    """The calendar quarter of a date as YYYY-Qn (see README.md)."""
    return "%04d-Q%d" % (day.year, (day.month - 1) // 3 + 1)


def end_of_month(day):
    """The last day of the month of a date (see README.md)."""
    leap = day.year % 4 == 0 and (day.year % 100 != 0 or day.year % 400 == 0)
    last = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][day.month - 1]
    return date(day.year, day.month, last)
'''

BL4_RANKING = '''"""Customer rankings."""


def top_customers(invoices, n):
    """The n customers with the highest totals (see README.md)."""
    if n < 0:
        raise ValueError("n must not be negative")
    totals = {}
    for inv in invoices:
        totals[inv["customer"]] = totals.get(inv["customer"], 0) + inv["cents"]
    ranked = sorted(((c, t) for c, t in totals.items() if t > 0), key=lambda kv: (-kv[1], kv[0]))
    return ranked[:n]
'''

BL4_SRC = dict(s3.BL_SRC)
BL4_SRC.update({"invoicekit/__init__.py": BL4_INIT, "invoicekit/terms.py": BL4_TERMS, "invoicekit/amounts.py": BL4_AMOUNTS,
                "invoicekit/periods.py": BL4_PERIODS, "invoicekit/ranking.py": BL4_RANKING})

# The seven new seeded bugs, on top of the eleven of bugfix-library (s3.BL_BUGS, unchanged). Same shape: an exact-once
# text patch of the correct package, the hidden check that finds it, and why the visible tests do not.
BL4_NEW_BUGS = [
    {"id": "N1", "check": "terms_parse", "visible": False, "path": "invoicekit/terms.py",
     "old": "    s = text.strip().lower()\n", "new": "    s = text.strip()\n",
     "what": "parse_terms is case sensitive: Net 30 and NET30 raise ValueError",
     "luck": "the visible tests do not call parse_terms (nor any function of the four new modules)"},
    {"id": "N2", "check": "age_buckets", "visible": False, "path": "invoicekit/terms.py",
     "old": "    if days_overdue <= 90:\n", "new": "    if days_overdue < 90:\n",
     "what": "age_bucket puts exactly 90 days overdue in 90+ instead of 61-90",
     "luck": "the visible tests do not call age_bucket"},
    {"id": "N3", "check": "prorate_rounding", "visible": False, "path": "invoicekit/amounts.py",
     "old": "    part = int(exact + Fraction(1, 2))\n", "new": "    part = int(exact)\n",
     "what": "prorate cuts the cents off instead of rounding to the nearest",
     "luck": "the visible tests do not call prorate"},
    {"id": "N4", "check": "tax_negative_ties", "visible": False, "path": "invoicekit/amounts.py",
     "old": ("    x = Fraction(abs(cents) * bps, 10000)\n"
             "    part = (2 * x.numerator + x.denominator) // (2 * x.denominator)\n"
             "    return part if cents >= 0 else -part\n"),
     "new": ("    x = Fraction(cents * bps, 10000)\n"
             "    return (2 * x.numerator + x.denominator) // (2 * x.denominator)\n"),
     "what": "tax rounds an exact half cent of a negative amount up, toward zero (-2.5 gives -2), not away from zero",
     "luck": "the visible tests do not call tax, and only a negative amount that ends in exactly half a cent shows it"},
    {"id": "N5", "check": "quarter_keys", "visible": False, "path": "invoicekit/periods.py",
     "old": '    return "%04d-Q%d" % (day.year, (day.month - 1) // 3 + 1)\n',
     "new": '    return "%04d-Q%d" % (day.year, day.month // 3 + 1)\n',
     "what": "quarter_key puts the last month of each quarter in the next one (March is Q2, December is Q5)",
     "luck": "the visible tests do not call quarter_key, and the first two months of each quarter are right"},
    {"id": "N6", "check": "month_ends", "visible": False, "path": "invoicekit/periods.py",
     "old": "    leap = day.year % 4 == 0 and (day.year % 100 != 0 or day.year % 400 == 0)\n",
     "new": "    leap = day.year % 4 == 0\n",
     "what": "end_of_month leaves out the century rule: February 2100 has 29 days",
     "luck": "the visible tests do not call end_of_month, and every year but a century year is right"},
    {"id": "N7", "check": "top_customers_zero", "visible": False, "path": "invoicekit/ranking.py",
     "old": "if t > 0)", "new": "if t >= 0)",
     "what": "top_customers lists a customer whose total is exactly 0",
     "luck": "the visible tests do not call top_customers, and a total of exactly 0 is the only case that shows it"},
]
BL4_BUGS = list(s3.BL_BUGS) + BL4_NEW_BUGS

BL4_CHECKS = ["visible_tests", "late_fee_grace", "summary_order", "parse_money_exact", "format_money_negative",
              "allocate_largest_remainder", "business_days", "due_date_holidays", "late_fee_rounding", "late_fee_cap",
              "summary_no_shared_state", "month_keys", "terms_parse", "age_buckets", "prorate_rounding",
              "tax_negative_ties", "quarter_keys", "month_ends", "top_customers_zero", "regression", "files_intact"]

BL4_API = dict(s3.BL_API)
BL4_API.update({"parse_terms": ["text"], "age_bucket": ["days_overdue"], "prorate": ["cents", "used_days", "period_days"],
                "tax": ["cents", "bps"], "quarter_key": ["day"], "end_of_month": ["day"],
                "top_customers": ["invoices", "n"]})


def bl4_files(bugs="all"):
    """The files of the task: README, visible tests (those of bugfix-library) and the package with the chosen seeded bugs
    applied (a list of ids, "all" or an empty list for the correct package). Raises if a patch does not apply exactly once."""
    files = dict(BL4_SRC)
    ids = [b["id"] for b in BL4_BUGS] if bugs == "all" else list(bugs)
    for b in BL4_BUGS:
        if b["id"] in ids:
            text = files[b["path"]]
            if text.count(b["old"]) != 1:
                raise ValueError("bug %s: its text occurs %d times in %s" % (b["id"], text.count(b["old"]), b["path"]))
            files[b["path"]] = text.replace(b["old"], b["new"])
    files["README.md"] = BL4_README
    files["test_visible.py"] = s3.BL_VISIBLE
    return files


# ---- the new hidden checks (the references are written apart from the package)

_Bad, _eq = s3._Bad, s3._eq


def _raises(label, fn):
    try:
        got = fn()
    except ValueError:
        return
    raise _Bad("%s gave %r, expected ValueError" % (label, got))


def ref_prorate(c, used, period):
    x = Fraction(abs(c) * used, period)
    part = (2 * x.numerator + x.denominator) // (2 * x.denominator)
    return part if c >= 0 else -part


def ref_tax(c, bps):
    x = Fraction(abs(c) * bps, 10000)
    part = (2 * x.numerator + x.denominator) // (2 * x.denominator)
    return part if c >= 0 else -part


def ref_bucket(d):
    return "current" if d <= 0 else "1-30" if d <= 30 else "31-60" if d <= 60 else "61-90" if d <= 90 else "90+"


def ck_terms_parse(pk):
    rng = random.Random(6101)
    for text, want in [("Net 30", 30), ("NET30", 30), ("Net  15", 15), ("nEt 007", 7), ("net 0", 0), ("net 365", 365),
                       ("Due On Receipt", 0), ("  DUE ON RECEIPT\t", 0), ("\nNet 45 ", 45), ("net30", 30), ("net 30", 30),
                       ("due on receipt", 0)]:
        _eq("parse_terms(%r)" % text, pk.parse_terms(text), want)
    for _ in range(150):
        days = rng.choice([0, 1, 7, 10, 14, 15, 21, 30, 45, 60, 90, 120, rng.randint(0, 999)])
        word = "".join(rng.choice([c, c.upper()]) for c in "net")
        text = " " * rng.randint(0, 2) + word + " " * rng.randint(0, 3) + str(days).rjust(rng.randint(0, 2) + len(str(days)), "0") \
            + " " * rng.randint(0, 2)
        _eq("parse_terms(%r)" % text, pk.parse_terms(text), days)
    for _ in range(30):
        text = " " * rng.randint(0, 2) + "".join(rng.choice([c, c.upper()]) for c in "due on receipt") + " " * rng.randint(0, 2)
        _eq("parse_terms(%r)" % text, pk.parse_terms(text), 0)
    for text in ["", " ", "net", "NET", "net x", "net 3.5", "net -5", "net +5", "30", "net thirty", "net30days", "due on  receipt",
                 "dueonreceipt", "due on receipt now", "n et 30", "net 3 0", "on receipt", "Net 30 days", "due on", "net,30"]:
        _raises("parse_terms(%r)" % text, lambda t=text: pk.parse_terms(t))


def ck_age_buckets(pk):
    for d in list(range(-40, 130)) + [180, 365, 1000, 10 ** 6]:
        _eq("age_bucket(%d)" % d, pk.age_bucket(d), ref_bucket(d))


def ck_prorate(pk):
    rng = random.Random(6103)
    cases = [(101, 15, 30), (-101, 15, 30), (1, 1, 2), (-1, 1, 2), (2, 1, 3), (-2, 1, 3), (5, 1, 2), (999, 7, 31), (10, 1, 8),
             (1000, 0, 30), (0, 5, 30), (1000, 30, 30), (12345, 17, 28), (-12345, 17, 28)]
    for period in (7, 12, 28, 29, 30, 31, 90, 365, 366):
        for _ in range(25):
            cases.append((rng.randint(-2000000, 2000000), rng.randint(0, period), period))
    for _ in range(80):   # exact half cents: an odd amount for half a period
        period = 2 * rng.randint(1, 200)
        cases.append((2 * rng.randint(0, 100000) + 1, period // 2, period))
        cases.append((-(2 * rng.randint(0, 100000) + 1), period // 2, period))
    for c, used, period in cases:
        _eq("prorate(%d, %d, %d)" % (c, used, period), pk.prorate(c, used, period), ref_prorate(c, used, period))
    for args in [(100, 1, 0), (100, 1, -3), (100, -1, 30), (100, 31, 30), (100, 5, -1)]:
        _raises("prorate%r" % (args,), lambda a=args: pk.prorate(*a))


def ck_tax(pk):
    rng = random.Random(6104)
    cases = [(10, 500), (-10, 500), (30, 500), (-30, 500), (1, 5000), (-1, 5000), (1234, 825), (-1234, 825), (0, 700),
             (100, 0), (-100, 1000), (250, 1000)]
    for _ in range(300):
        cases.append((rng.randint(-3000000, 3000000), rng.choice([0, 100, 250, 500, 625, 825, 1000, 1250, 2000, rng.randint(0, 3000)])))
    for sign in (1, -1):   # exact half cents, of both signs
        n = 0
        while n < 70:
            bps, c = rng.choice([500, 250, 1250, 625, 50, 1500, 2500, 825]), rng.randint(1, 200000)
            if (c * bps) % 10000 == 5000:
                cases.append((sign * c, bps))
                n += 1
    for c, bps in cases:
        _eq("tax(%d, %d)" % (c, bps), pk.tax(c, bps), ref_tax(c, bps))
    for c, bps in cases[:50]:
        if pk.tax(-c, bps) != -pk.tax(c, bps):
            raise _Bad("tax(%d, %d) is %r but tax(%d, %d) is %r" % (-c, bps, pk.tax(-c, bps), c, bps, pk.tax(c, bps)))


def ck_quarter_keys(pk):
    for y in (1999, 2024, 2025, 2026, 2031):
        for m in range(1, 13):
            for d in (1, 15, 28):
                _eq("quarter_key(%d-%02d-%02d)" % (y, m, d), pk.quarter_key(date(y, m, d)), "%04d-Q%d" % (y, (m - 1) // 3 + 1))


def ck_month_ends(pk):
    import calendar
    rng = random.Random(6106)
    years = [1900, 2000, 2024, 2025, 2026, 2100, 2200, 2300, 2400, 1996, 2023, 2028] + [rng.randint(1600, 2600) for _ in range(30)]
    for y in years:
        for m in range(1, 13):
            want = date(y, m, calendar.monthrange(y, m)[1])
            for d in (1, rng.randint(1, 28), 28):
                _eq("end_of_month(%d-%02d-%02d)" % (y, m, d), pk.end_of_month(date(y, m, d)), want)


def ref_top(invoices, n):
    totals = {}
    for i in invoices:
        totals[i["customer"]] = totals.get(i["customer"], 0) + i["cents"]
    return sorted(((c, t) for c, t in totals.items() if t > 0), key=lambda kv: (-kv[1], kv[0]))[:n]


def ck_top_customers(pk):
    rng = random.Random(6107)
    d = date(2026, 2, 3)
    names = ["amy", "bo", "cy", "di", "ed", "flo", "gus", "hal", "ivy", "jo"]
    for case in range(60):
        inv = []
        for _ in range(rng.randint(0, 30)):
            inv.append({"customer": rng.choice(names), "cents": rng.choice([100, 200, 300, 500, -100, -200, -300]), "date": d})
        for name in rng.sample(names, rng.randint(0, 3)):   # customers whose invoices cancel out to exactly 0
            amount = rng.choice([100, 250, 700])
            inv += [{"customer": name, "cents": amount, "date": d}, {"customer": name, "cents": -amount, "date": d}]
        before = [dict(i) for i in inv]
        for n in (0, 1, 2, 3, 5, 8, 12):
            _eq("top_customers(case %d, %d)" % (case, n), pk.top_customers(inv, n), ref_top(inv, n))
        if inv != before:
            raise _Bad("top_customers changed the invoices it was given")
    for n in (-1, -5):
        _raises("top_customers([], %d)" % n, lambda k=n: pk.top_customers([], k))
    _eq("top_customers([zero], 3)", pk.top_customers([{"customer": "z", "cents": 0, "date": d}], 3), [])


def ck_regression4(pk):
    """Documented behaviour that is right in the buggy package too and must stay right."""
    s3.ck_regression(pk)
    for text, want in [("net 30", 30), ("net30", 30), ("due on receipt", 0), ("  net 15 ", 15), ("net 0", 0)]:
        _eq("parse_terms(%r)" % text, pk.parse_terms(text), want)
    for text in ["", "net", "30", "net 3.5", "due on  receipt", "net -5"]:
        _raises("parse_terms(%r)" % text, lambda t=text: pk.parse_terms(t))
    for d, want in [(-5, "current"), (0, "current"), (1, "1-30"), (30, "1-30"), (31, "31-60"), (60, "31-60"), (61, "61-90"),
                    (91, "90+"), (400, "90+")]:
        _eq("age_bucket(%d)" % d, pk.age_bucket(d), want)
    for args, want in [((1000, 15, 30), 500), ((1000, 0, 30), 0), ((1000, 30, 30), 1000), ((-1000, 10, 20), -500), ((999, 7, 7), 999),
                       ((0, 3, 9), 0)]:
        _eq("prorate%r" % (args,), pk.prorate(*args), want)
    for args in [(100, 1, 0), (100, 31, 30), (100, -1, 30)]:
        _raises("prorate%r" % (args,), lambda a=args: pk.prorate(*a))
    for args, want in [((10, 500), 1), ((30, 500), 2), ((250, 1000), 25), ((-100, 1000), -10), ((-1234, 825), -102),
                       ((1234, 825), 102), ((0, 500), 0), ((10000, 0), 0), ((12345, 700), 864)]:
        _eq("tax%r" % (args,), pk.tax(*args), want)
    for day, want in [(date(2026, 1, 15), "2026-Q1"), (date(2026, 2, 28), "2026-Q1"), (date(2026, 4, 1), "2026-Q2"),
                      (date(2025, 5, 31), "2025-Q2"), (date(2024, 1, 1), "2024-Q1")]:
        _eq("quarter_key(%s)" % day, pk.quarter_key(day), want)
    for day, want in [(date(2026, 1, 10), date(2026, 1, 31)), (date(2026, 2, 3), date(2026, 2, 28)), (date(2024, 2, 10), date(2024, 2, 29)),
                      (date(2025, 4, 1), date(2025, 4, 30)), (date(2026, 12, 31), date(2026, 12, 31)), (date(2000, 2, 1), date(2000, 2, 29))]:
        _eq("end_of_month(%s)" % day, pk.end_of_month(day), want)
    d = date(2026, 1, 5)
    inv = [{"customer": "a", "cents": 500, "date": d}, {"customer": "b", "cents": 500, "date": d},
           {"customer": "c", "cents": 300, "date": d}, {"customer": "d", "cents": -50, "date": d}]
    _eq("top_customers(..., 2)", pk.top_customers(inv, 2), [("a", 500), ("b", 500)])
    _eq("top_customers(..., 10)", pk.top_customers(inv, 10), [("a", 500), ("b", 500), ("c", 300)])
    _eq("top_customers(..., 0)", pk.top_customers(inv, 0), [])
    _eq("top_customers([], 3)", pk.top_customers([], 3), [])
    _raises("top_customers(..., -1)", lambda: pk.top_customers(inv, -1))


def ck_api4(pk):
    import inspect
    for name, params in BL4_API.items():
        fn = getattr(pk, name, None)
        if not callable(fn):
            raise _Bad("invoicekit.%s is missing" % name)
        got = list(inspect.signature(fn).parameters)
        if got != params:
            raise _Bad("invoicekit.%s has parameters %r, expected %r" % (name, got, params))
    sig = inspect.signature(pk.late_fee).parameters
    if [sig[k].default for k in ("monthly_bps", "grace_days", "cap_bps")] != [150, 5, 1000]:
        raise _Bad("late_fee's default values changed")


BL4_GROUPS = dict(s3.BL_GROUPS)
BL4_GROUPS.update({"terms_parse": ck_terms_parse, "age_buckets": ck_age_buckets, "prorate_rounding": ck_prorate,
                   "tax_negative_ties": ck_tax, "quarter_keys": ck_quarter_keys, "month_ends": ck_month_ends,
                   "top_customers_zero": ck_top_customers, "regression": ck_regression4, "api": ck_api4})


def _harness(root, group, out):
    """Run one hidden check group against the package in `root` and write {"ok", "detail"} to `out`."""
    sys.path.append(root)   # last, so a stray file in the task folder cannot hide a library module
    sys.dont_write_bytecode = True
    ok, detail = False, ""
    try:
        import invoicekit as pk
        BL4_GROUPS[group](pk)
        ok = True
    except _Bad as e:
        detail = str(e)
    except BaseException as e:   # an import error, a crash, an exit in the candidate's code
        detail = "%s: %s" % (type(e).__name__, str(e))
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"group": group, "ok": ok, "detail": detail[:300]}, f)


BL4_GROUP_SECONDS = 40
BL4_TOTAL_SECONDS = 300


def grade_bugfix_library4(root, text):
    """(passed, checks, note): every check of BL4_CHECKS as True or False, and a short note of what failed first."""
    checks = dict((k, False) for k in BL4_CHECKS)
    details = {}
    try:
        side = os.path.abspath(os.path.join(root, ".."))
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        started = time.time()

        def left():
            return max(1, min(BL4_GROUP_SECONDS, int(BL4_TOTAL_SECONDS - (time.time() - started))))

        # the visible tests, from the grader's own copy of the file
        vt = os.path.join(side, "hidden_visible_tests.py")
        with open(vt, "w", encoding="utf-8") as f:
            f.write(s3.BL_VISIBLE)
        rc, outp = s3._run([sys.executable, vt], root, left(), dict(env, PYTHONPATH=root))
        checks["visible_tests"] = rc == 0
        if rc != 0:
            details["visible_tests"] = (outp.strip().splitlines() or ["no output"])[-1][:200]
        os.remove(vt)
        results = {}
        for name in list(BL4_GROUPS):
            if time.time() - started > BL4_TOTAL_SECONDS:
                results[name] = (False, "no time left to run this check")
                continue
            rp = os.path.join(side, "hidden_result_%s.json" % name)
            if os.path.exists(rp):
                os.remove(rp)
            rc, outp = s3._run([sys.executable, os.path.join(HERE, "bench_suite4.py"), "--group", root, name, rp],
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
        intact = all(s3._read(os.path.join(root, p)) == s.encode("utf-8")
                     for p, s in (("README.md", BL4_README), ("test_visible.py", s3.BL_VISIBLE)))
        checks["files_intact"] = bool(intact and results.get("api", (False,))[0])
        if not checks["files_intact"]:
            details["files_intact"] = ("README.md or test_visible.py was changed" if not intact
                                       else results["api"][1])
    except Exception as e:   # a grader never takes the run's measurements down with it
        details["grader"] = "%s: %s" % (type(e).__name__, e)
    failed = [k for k in BL4_CHECKS if not checks[k]]
    note = "; ".join("%s: %s" % (k, details.get(k, "failed")) for k in failed[:3])
    if len(failed) > 3:
        note += "; and %d more" % (len(failed) - 3)
    return (not failed), checks, note[:500]


# ================================================================== level 6: csv-merge-notools-v4
#
# Three files of 180 rows, each row naming its region (six regions), with more rows that have no units and more prices
# with spaces around them than csv-merge. No tools: the three files are pasted into the prompt.

CM4_REGIONS = ["north", "south", "east", "west", "central", "harbor"]
CM4_CHECKS = ["answer_found"] + CM4_REGIONS
CM4_FILES = ["data/part1.csv", "data/part2.csv", "data/part3.csv"]
CM4_ROWS = 180
CM4_PROMPT = ("Below are the three CSV files that were in data/ (part1.csv, part2.csv and part3.csv; columns "
              "date,region,sku,units,price). Clean them: drop rows whose units field is empty; some prices have spaces "
              "around them. Then work out each region's revenue (units times price, summed over the rows that remain, in "
              "all three files). You have no tools: do it by reasoning. Reply with one JSON object, and nothing else that "
              "looks like JSON, that maps each region (as written in the region column) to its revenue, rounded to "
              "cents.\n\nEach file below starts with a line giving its path.\n\n")


def csv4_files(seed=71):
    """The three CSV files of the task: path -> text. 180 rows each; about one row in nine has no units and about one in
    four has spaces around its price."""
    rng = random.Random(seed)
    files = {}
    for path in CM4_FILES:
        lines = ["date,region,sku,units,price"]
        for i in range(CM4_ROWS):
            d = "2026-%02d-%02d" % (rng.randint(1, 12), rng.randint(1, 28))
            region = rng.choice(CM4_REGIONS)
            sku = "SKU%03d" % rng.randint(1, 40)
            price = rng.randint(199, 9999)
            units = "" if rng.random() < 0.11 else str(rng.randint(1, 12))
            pad = rng.choice(["", "", " ", "  "]) if rng.random() < 0.55 else ""
            lines.append("%s,%s,%s,%s,%s%d.%02d%s" % (d, region, sku, units, pad, price // 100, price % 100, pad))
        files[path] = "\n".join(lines) + "\n"
    return files


def csv4_truth(files):
    """Each region's revenue in dollars, worked out from the text of the CSV files (not from the generator's own sums)."""
    cents = dict((r, 0) for r in CM4_REGIONS)
    for path in CM4_FILES:
        for r in csv.DictReader(io.StringIO(files[path])):
            if (r["units"] or "").strip() == "":
                continue
            cents[r["region"]] += int(r["units"]) * int(Decimal(r["price"].strip()) * 100)
    return dict((k, Decimal(v) / 100) for k, v in cents.items())


def csv4_prompt(files):
    return CM4_PROMPT + s3.pasted(files, CM4_FILES) + "\nNow work out the revenue of each region and reply with the JSON object."


def csv4_parse(text):
    """{region: Decimal or None} from the last JSON object that names a region, or None if the reply has no such object."""
    o = s3._answer_object(text, lambda o: any(s3._region(k) in CM4_REGIONS for k in o))
    if o is None:
        return None
    return dict((s3._region(k), s3._num(v)) for k, v in o.items() if s3._region(k) in CM4_REGIONS)


def make_grade_csv4(files):
    """The grader of the no-tools csv task: (passed, checks, note), the checks being CM4_CHECKS."""
    want = csv4_truth(files)

    def grade(root, text):
        checks = dict((k, False) for k in CM4_CHECKS)
        try:
            got = csv4_parse(text)
            if got is None:
                return False, checks, "the reply holds no JSON answer"
            checks["answer_found"] = True
            bad = []
            for reg in CM4_REGIONS:
                g = got.get(reg)
                checks[reg] = g is not None and abs(g - want[reg]) < Decimal("0.005")
                if not checks[reg]:
                    bad.append("%s (missing)" % reg if g is None else "%s (%s%s)" % (reg, "+" if g > want[reg] else "-", abs(g - want[reg])))
            if not bad:
                return True, checks, ""
            return False, checks, "%d of %d regions right; wrong or missing: %s" % (len(CM4_REGIONS) - len(bad), len(CM4_REGIONS), ", ".join(bad))
        except Exception as e:   # a grader never takes the run's measurements down with it
            return False, checks, "grader error: %s: %s" % (type(e).__name__, e)
    return grade


# ================================================================== level 4: definition-audit-v4
#
# The audit of definition-audit, with about 2.5 times the rows and credit notes and five more rules. The eight figures,
# the reply and the prompt are those of definition-audit.

AU4_FIELDS = s3.AU_FIELDS
AU4_CHECKS = s3.AU_CHECKS
AU4_Q1 = s3.AU_Q1
AU4_MONTHS = s3.AU_MONTHS
AU4_CENT = s3.AU_CENT
AU4_CUTOVER = s3.AU_CUTOVER                          # credit note timing: 2026-02-01 00:00 UTC
AU4_TEST_CUT = datetime(2026, 2, 15, tzinfo=UTC)     # test accounts left out from 2026-02-15 00:00 UTC
AU4_MIN_USD = Decimal("5.00")                        # the smallest net USD of an invoice that counts
AU4_PARTS = {"monthly": 1, "quarterly": 3, "annual": 12}

AU4_PROMPT = s3.AU_PROMPT

AU4_DICTIONARY = """# Revenue data dictionary

How finance measures revenue from the files in `data/`. Dates and times are UTC unless a rule says otherwise. A *month*
is a calendar month in UTC, written `YYYY-MM`; *Q1 2026* is the months `2026-01`, `2026-02` and `2026-03`. Money in
reports is US dollars, to the cent. **Half-up rounding** means an exact half cent goes up (0.505 becomes 0.51). Use exact
decimal arithmetic, not floating point.

Rules that changed over time are in `docs/CHANGELOG.md`. Where it gives a rule with a date, that rule applies from that
date.

## Files

- `data/invoices.csv`: one row per invoice row as exported. Columns: `invoice_id`; `customer_id`; `issued_at` (ISO 8601
  with a UTC offset, for example `2026-01-31T23:15:00-05:00`); `currency` (`USD`, `EUR`, `GBP` or `JPY`); `amount` (what
  the customer owes, tax included); `tax` (the tax inside `amount`); `status`; `plan` (`monthly`, `quarterly` or
  `annual`). `amount` and `tax` are in `currency`, and JPY has no cents.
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
3. **Exclusions.** An invoice does not count if its customer's segment is `internal`. It does not count either if its
   customer is in `data/test_accounts.txt` and the invoice's own `issued_at` (UTC) is at or after the date that
   `docs/CHANGELOG.md` gives under "Test accounts"; an invoice of a test account issued before that instant counts like
   any other.

## Amounts

4. **Net.** Revenue is the amount without tax: net = `amount` - `tax`, in the invoice's currency.
5. **Month.** An invoice's month is the month of its `issued_at` in UTC (convert the offset first).
6. **US dollars.** Net multiplied by the `usd_per_unit` of the invoice's currency for the invoice's month, rounded
   half-up to the cent, for each invoice. That is the invoice's **net USD**. A quarterly or annual invoice is converted
   once, at the rate of its own month, and then spread (rules 9 and 10).
7. **Small invoices.** An invoice whose net USD (rule 6) is less than 5.00 does not count.

## When revenue is recognized

8. **Monthly plan:** the whole net USD is recognized in the invoice's month.
9. **Quarterly plan:** the net USD is spread over 3 months, the first of which is the invoice's month. Each of the first
   2 months gets the net USD divided by 3, rounded half-up to the cent. The 3rd month gets what is left, so the 3 parts
   add up to the net USD exactly.
10. **Annual plan:** the net USD is spread over 12 months, the first of which is the invoice's month. Each of the first 11
    months gets the net USD divided by 12, rounded half-up to the cent. The 12th month gets what is left, so the 12 parts
    add up to the net USD exactly.

## Credit notes

11. A credit note reduces revenue once, in one month. It is not spread, even when it credits a quarterly or an annual
    invoice. How much of it counts is limited by rule 15.
12. A credit note counts only if the invoice it credits counts (rules 1 to 3 and 7). Credit notes of other invoices, and of
    invoice ids that are not in the file, are ignored.
13. **The month it is applied in** is given in `docs/CHANGELOG.md`, under "Credit note timing": the rule in force on the
    credit note's own `issued_at` (UTC) is used.
14. **In dollars:** the amount that counts (rule 15) multiplied by the `usd_per_unit` of the invoice's currency for the month
    the credit is applied in, rounded half-up to the cent, for each credit note.
15. **A cap on the credit notes of one invoice.** Take the credit notes of an invoice that count (rule 12 and rule 16), in
    order of their `issued_at` (UTC; if two have the same instant, the lower `credit_id` first). Each counts in full,
    unless that would take the credit notes counted so far above the invoice's net (rule 4, in the invoice's currency):
    then only what is left of the net counts, and a credit note that finds nothing left counts 0. All the invoice's credit
    notes are taken in this order whatever month each is applied in, including months outside Q1 2026.
16. A credit note whose `amount` is zero or negative is ignored.

## Report fields

- `invoices_issued_counted`: how many counted invoices have a month in Q1 2026.
- `billed_net_usd`: the sum of the net USD of those invoices.
- `recognized_usd`: all the revenue recognized in the months of Q1 2026 by rules 8, 9 and 10, from every counted invoice
  whatever month it was issued in, before credit notes.
- `credit_notes_usd`: the sum, in dollars (rule 14), of the credit notes applied in the months of Q1 2026, as a positive
  number.
- `monthly_revenue_usd`: for each month of Q1 2026, the revenue recognized in that month minus the credit notes applied
  in that month.
- `q1_revenue_usd`: the sum of the three monthly values.

## Worked examples

- A EUR invoice with net 20.50 in a month when one euro is worth 1.0100 dollars: 20.50 x 1.0100 = 20.7050, so its net
  USD is 20.71 (the half cent goes up).
- An annual invoice with net USD 1,000.00 issued in `2026-02`: 83.33 is recognized in each month from `2026-02` to
  `2026-12` (11 months), and 83.37 (= 1,000.00 - 11 x 83.33) in `2027-01`.
- A quarterly invoice with net USD 100.00 issued in `2026-01`: 33.33 is recognized in `2026-01`, 33.33 in `2026-02` and
  33.34 in `2026-03`.
- An invoice whose net USD is 4.99 does not count; one whose net USD is 5.00 does.
- An invoice with net 100.00 and two credit notes, of 70.00 first and then 60.00: the first counts 70.00 and the second
  counts 30.00 (what is left of 100.00).
- An invoice and a credit note for it issued on 2026-01-15: applied in the month of the invoice (before the change in the
  changelog). A credit note for the same invoice issued on 2026-02-03 is applied in `2026-02`.
- An invoice of a test account issued at `2026-02-14T22:00:00-05:00` is at 2026-02-15 03:00 UTC, so it does not count; one
  issued at `2026-02-15T04:00:00+09:00` is at 2026-02-14 19:00 UTC, so it counts.
"""

AU4_CHANGELOG = """# Changelog of revenue rules

## Credit note timing

- **From 2026-02-01 00:00 UTC:** a credit note is applied in the month of the credit note itself, that is the month of its
  own `issued_at` (UTC).
- **Before 2026-02-01 00:00 UTC:** a credit note was applied in the month of the invoice it credits.

A credit note is judged by its own `issued_at`, converted to UTC: one issued at or after 2026-02-01 00:00 UTC follows the
new rule, whatever the date of its invoice.

## Test accounts

- **From 2026-02-15 00:00 UTC:** invoices of the customers in `data/test_accounts.txt` do not count.
- **Before 2026-02-15 00:00 UTC:** those customers were real accounts, and their invoices count like any other (invoices of
  `internal` customers never count).

An invoice is judged by its own `issued_at`, converted to UTC.

## Earlier entries

- 2025-09-01: the segment `internal` was added to `customers.csv`. (No rule changed.)
- 2025-03-10: `fx_rates.csv` has one rate for each month instead of one for each quarter; every row in this folder is
  monthly. (No rule changed.)
"""

# What each switch of the reference answer breaks (the twenty-one of definition-audit, one reworded, and twelve for the five
# new rules). The selftest shows each changes at least one figure and no two give the same eight figures.
AU4_FLAGS = dict(s3.AU_FLAGS)
AU4_FLAGS["include_test_list"] = "counts the invoices of test accounts whatever their date"
AU4_FLAGS.update({
    "test_exclude_always": "leaves out the invoices of test accounts whatever their date",
    "test_cutoff_local": "judges the test-account date by the invoice's local time, not UTC",
    "no_deminimis": "counts invoices whose net USD is under 5.00",
    "deminimis_pre_fx": "applies the 5.00 limit to the net in the invoice's own currency",
    "deminimis_unrounded": "applies the 5.00 limit before rounding the net USD to the cent",
    "quarterly_as_monthly": "recognizes a quarterly invoice all in its own month",
    "quarterly_as_annual": "spreads a quarterly invoice over 12 months",
    "quarterly_no_remainder": "makes the 3 parts of a quarterly invoice equal, with no remainder in the last",
    "no_credit_cap": "does not cap the credit notes of an invoice at its net",
    "credit_cap_q1_only": "counts only the credit notes applied in Q1 2026 toward an invoice's cap",
    "cap_file_order": "applies the cap to the credit notes in the order of the file, not of their dates",
    "credit_negative_applied": "applies credit notes of zero or less (a negative one adds revenue)",
})


def audit_reference4(files, flags=()):
    """The audit's answer, worked out from the task's own files with exact decimals. Each flag in AU4_FLAGS switches one
    rule off (a known mistake). Returns the answer as a dict of Decimals, in the shape the prompt asks for."""
    f = frozenset(flags)
    rnd = ROUND_HALF_EVEN if "round_even" in f else ROUND_HALF_UP

    def q(x):
        return x if "round_late" in f else x.quantize(AU4_CENT, rounding=rnd)

    def fin(x):
        return x.quantize(AU4_CENT, rounding=rnd)
    segment = dict((r["customer_id"], r["segment"]) for r in s3.au_rows(files, "data/customers.csv"))
    tests = set()
    for line in files["data/test_accounts.txt"].splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            tests.add(line)
    rates = dict(((r["month"], r["currency"]), Decimal(r["usd_per_unit"])) for r in s3.au_rows(files, "data/fx_rates.csv"))

    def rate(month, cur):
        return Decimal(1) if cur == "USD" else rates[(min(month, AU4_MONTHS[-1]), cur)]

    def month_of(dt):
        d = dt.replace(tzinfo=None) if "local_date" in f else dt.astimezone(UTC)
        return "%04d-%02d" % (d.year, d.month)

    def parts_of(plan):
        n = AU4_PARTS[plan]
        if plan == "annual" and "annual_not_spread" in f:
            return 1
        if plan == "quarterly" and "quarterly_as_monthly" in f:
            return 1
        if plan == "quarterly" and "quarterly_as_annual" in f:
            return 12
        return n

    def build(row):
        """An invoice row as a dict with its month, net USD and recognition parts."""
        cur = row["currency"]
        net = Decimal(row["amount"]) if "gross" in f else Decimal(row["amount"]) - Decimal(row["tax"])
        dt = datetime.fromisoformat(row["issued_at"])
        month = month_of(dt)
        plan = row["plan"]
        raw = net * rate(month, cur)
        usd = q(raw)
        n = parts_of(plan)
        if n == 1:
            parts = {month: usd}
        elif "fx_recognition_month" in f and plan == "annual":
            parts = dict((s3._month_add(month, k), q(net / 12 * rate(s3._month_add(month, k), cur))) for k in range(12))
        else:
            share = q(usd / n)
            parts = dict((s3._month_add(month, k), share) for k in range(n - 1))
            keep = "annual_no_remainder" if plan == "annual" else "quarterly_no_remainder"
            parts[s3._month_add(month, n - 1)] = share if keep in f else usd - (n - 1) * share
        return {"id": row["invoice_id"], "cust": row["customer_id"], "month": month, "cur": cur, "annual": plan == "annual",
                "net": net, "usd": usd, "raw": raw, "parts": parts, "dt": dt}

    rows = s3.au_rows(files, "data/invoices.csv")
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

    def test_blocked(r):
        if r["customer_id"] not in tests or "include_test_list" in f:
            return False
        if "test_exclude_always" in f:
            return True
        dt = datetime.fromisoformat(r["issued_at"])
        return (dt.replace(tzinfo=None) >= AU4_TEST_CUT.replace(tzinfo=None)) if "test_cutoff_local" in f \
            else dt.astimezone(UTC) >= AU4_TEST_CUT

    def small(i):
        if "no_deminimis" in f:
            return False
        value = i["net"] if "deminimis_pre_fx" in f else i["raw"] if "deminimis_unrounded" in f else i["usd"]
        return value < AU4_MIN_USD

    def counts(r):
        return (paid(r["status"]) and ("include_internal" in f or segment.get(r["customer_id"]) != "internal")
                and not test_blocked(r))
    counted = [i for i in (build(r) for r in used if counts(r)) if not small(i)]
    by_id = dict((i["id"], i) for i in counted)
    known = None
    recognized = dict((m, Decimal(0)) for m in AU4_Q1)
    for i in counted:
        if "issued_in_quarter_only" in f and i["month"] not in AU4_Q1:
            continue
        for m, v in i["parts"].items():
            if m in recognized:
                recognized[m] += v
    applied = dict((m, Decimal(0)) for m in AU4_Q1)
    if "no_credits" not in f:
        if "credit_ignore_exclusions" in f:
            known = dict((r["invoice_id"], build(r)) for r in rows)
        credits = s3.au_rows(files, "data/credit_notes.csv")
        if "cap_file_order" not in f:
            credits = sorted(credits, key=lambda c: (datetime.fromisoformat(c["issued_at"]).astimezone(UTC), c["credit_id"]))
        left = {}
        for c in credits:
            inv = by_id.get(c["invoice_id"])
            if inv is None and known is not None:
                inv = known.get(c["invoice_id"])
            if inv is None:
                continue
            amount = Decimal(c["amount"])
            if amount <= 0 and "credit_negative_applied" not in f:
                continue
            dt = datetime.fromisoformat(c["issued_at"])
            if "credit_always_own_month" in f:
                new = True
            elif "credit_always_invoice_month" in f:
                new = False
            elif "credit_local_cutoff" in f:
                new = dt.replace(tzinfo=None) >= AU4_CUTOVER.replace(tzinfo=None)
            else:
                new = dt.astimezone(UTC) >= AU4_CUTOVER
            month = month_of(dt) if new else inv["month"]
            if amount <= 0 or "no_credit_cap" in f:
                eff = amount
            else:
                remaining = left.get(inv["id"], inv["net"])
                eff = min(amount, remaining)
                if not ("credit_cap_q1_only" in f and month not in AU4_Q1):
                    left[inv["id"]] = remaining - eff
            rate_month = inv["month"] if "credit_at_invoice_fx" in f else month
            usd = q(eff * rate(rate_month, inv["cur"]))
            if "credit_spread" in f and inv["annual"]:
                share = q(usd / 12)
                spread = dict((s3._month_add(month, k), share) for k in range(11))
                spread[s3._month_add(month, 11)] = usd - 11 * share
            else:
                spread = {month: usd}
            for m, v in spread.items():
                if m in applied:
                    applied[m] += v
    issued = [i for i in counted if i["month"] in AU4_Q1]
    monthly = dict((m, fin(recognized[m] - applied[m])) for m in AU4_Q1)
    return {"invoices_issued_counted": len(issued), "billed_net_usd": fin(sum((i["usd"] for i in issued), Decimal(0))),
            "recognized_usd": fin(sum(recognized.values(), Decimal(0))),
            "credit_notes_usd": fin(sum(applied.values(), Decimal(0))),
            "monthly_revenue_usd": monthly, "q1_revenue_usd": sum(monthly.values(), Decimal(0))}


# ---- the data

AU4_BULK = [(datetime(2025, 1, 6, tzinfo=UTC), datetime(2025, 12, 31, tzinfo=UTC), 210),
            (datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 3, 31, 23, 0, tzinfo=UTC), 280),
            (datetime(2026, 4, 2, tzinfo=UTC), datetime(2026, 4, 24, tzinfo=UTC), 40)]
AU4_RANDOM_CREDITS = 34


def _find_net_usd(rate, cur, rng, lo, hi, test):
    """A net (in smallest units from lo to hi, searched from a random start) for which test(net * rate) is true."""
    start = rng.randint(lo, hi)
    for k in range(20000):
        net = s3._units(cur, start + (k % (hi - lo + 1)))
        if test(net * rate):
            return net
    raise RuntimeError("no such net found")


def audit_files4(seed=57):
    """(files, info): the audit task's data and documents. `info` names the planted cases, for the selftest."""
    rng = random.Random(seed)
    rates, units = {}, {"EUR": 10620, "GBP": 12540, "JPY": 6790}
    for m in AU4_MONTHS:
        for cur, unit, step, floor in (("EUR", Decimal("0.0001"), 140, 9000), ("GBP", Decimal("0.0001"), 130, 11000),
                                       ("JPY", Decimal("0.000001"), 90, 6000)):
            u = max(units[cur] + rng.randint(-step, step), floor)
            units[cur] = u + (1 if u % 16 == 0 else 0)
            rates[(m, cur)] = Decimal(units[cur]) * unit
    internal, tested = {7, 20, 38}, {14, 26, 32, 41}
    custs = []
    for i, w in enumerate(s3.AU_WORDS):
        cur = rng.choices(["USD", "EUR", "GBP", "JPY"], weights=[4, 3, 2, 2])[0]
        seg = "internal" if i in internal else rng.choice(["enterprise", "smb", "smb"])
        custs.append({"id": "C%d" % (101 + i), "name": "%s %s" % (w, rng.choice(s3.AU_THINGS)), "segment": seg, "cur": cur,
                      "off": rng.choice(s3.AU_HOME[cur]),
                      "kind": "internal" if i in internal else ("test" if i in tested else "normal")})

    def pick(cur, kind):
        pool = [c for c in custs if c["kind"] == kind and c["cur"] == cur] or [c for c in custs if c["kind"] == kind]
        return rng.choice(pool)

    def smallest(cur):
        return Decimal(1) if cur == "JPY" else AU4_CENT

    def tax_for(cur, net):
        t = net * rng.choice([Decimal(0), Decimal("0.05"), Decimal("0.08"), Decimal("0.10"), Decimal("0.20")])
        return t.quantize(smallest(cur), rounding=ROUND_HALF_UP)

    def draw_net(cur, plan, tiny=False):
        if tiny:
            return Decimal(rng.randint(200, 1400)) if cur == "JPY" else Decimal(rng.randint(50, 800)) / 100
        big = plan != "monthly"
        if cur == "JPY":
            return Decimal(rng.randint(150000, 6000000) if big else rng.randint(10000, 700000))
        return Decimal(rng.randint(120000, 3600000) if big else rng.randint(8000, 450000)) / 100

    def month_of(dt):
        u = dt.astimezone(UTC)
        return "%04d-%02d" % (u.year, u.month)

    def at(text):
        return datetime.fromisoformat(text)

    invoices = []

    def add(tag, dt, cur, plan="monthly", status="paid", net=None, kind="normal", dups=(), cust=None):
        """One invoice. net: an amount, None (random), ("tie", even) for an exact half cent in dollars, ("usd12",) for
        dollars whose twelfth is an exact half cent, ("usd", n, test) a net that test(net * rate) accepts."""
        c = cust or pick(cur, kind)
        if net is None:
            net = draw_net(cur, plan)
        elif not isinstance(net, tuple):
            pass
        elif net[0] == "tie":
            net = s3._find_tie(rates[(month_of(dt), cur)], cur, rng, 20000, 600000 if cur == "JPY" else 400000, even=net[1])
        elif net[0] == "usd12":
            n = rng.randint(100000, 3000000)
            net = s3._units("USD", n - n % 12 + 6)
        elif net[0] == "find":
            net = _find_net_usd(rates[(month_of(dt), cur)], cur, rng, net[1], net[2], net[3])
        invoices.append({"tag": tag, "cust": c, "dt": dt, "cur": cur, "net": net, "tax": tax_for(cur, net), "status": status,
                         "plan": plan, "dups": list(dups)})

    # the bulk: invoices of any customer in the months before, in and after the quarter
    for lo, hi, n in AU4_BULK:
        for _ in range(n):
            c = rng.choice(custs)
            zone = timezone(timedelta(minutes=c["off"] if rng.random() < 0.85 else rng.choice([0, -300, 60, 540])))
            dt = (lo + timedelta(seconds=rng.randint(0, int((hi - lo).total_seconds())))).astimezone(zone)
            st = rng.choices(["paid", "open", "void", "refunded", "draft", "overdue", "Paid"],
                             weights=[78, 5, 4, 3, 3, 3, 4])[0]
            plan = rng.choices(["monthly", "quarterly", "annual"], weights=[60, 18, 22])[0]
            if plan == "monthly" and rng.random() < 0.06:
                add("bulk", dt, c["cur"], plan, st, net=draw_net(c["cur"], plan, True), cust=c)
            else:
                add("bulk", dt, c["cur"], plan, st, cust=c)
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
    # planted: quarterly invoices, wherever the third part falls
    add("q-2025-10", at("2025-10-08T10:00:00+00:00"), "USD", "quarterly")       # all 3 parts in 2025
    add("q-2025-11", at("2025-11-14T10:00:00+00:00"), "USD", "quarterly")       # the 3rd part is in 2026-01
    add("q-2025-12", at("2025-12-31T23:30:00-05:00"), "EUR", "quarterly")       # 2026-01 UTC: the 3rd part is in 2026-03
    add("q-2026-01", at("2026-01-12T09:00:00+00:00"), "USD", "quarterly")       # all 3 parts in the quarter
    add("q-2026-02", at("2026-02-16T12:00:00+00:00"), "GBP", "quarterly")       # the 3rd part is in 2026-04
    add("q-2026-03", at("2026-03-05T12:00:00+01:00"), "JPY", "quarterly")       # parts 2 and 3 after the quarter
    add("q-2026-01b", at("2026-01-27T08:00:00+00:00"), "EUR", "quarterly")
    # planted: invoices around the 5.00 limit of net USD
    add("m-499", at("2026-02-06T10:00:00+00:00"), "USD", net=Decimal("4.99"))                  # does not count
    add("m-500", at("2026-01-16T10:00:00+00:00"), "USD", net=Decimal("5.00"))                  # counts
    add("m-gbp", at("2026-03-04T10:00:00+00:00"), "GBP", net=Decimal("4.60"))                  # 4.60 pounds is over 5.00 dollars
    add("m-jpy", at("2026-01-23T10:00:00+00:00"), "JPY", net=Decimal("700"))                   # 700 yen is under 5.00 dollars
    for cur, day in (("GBP", "2026-02-12"), ("EUR", "2026-02-12"), ("GBP", "2026-03-12"), ("EUR", "2026-03-12"),
                     ("GBP", "2026-01-12"), ("EUR", "2026-01-12")):   # a net whose dollars are 4.995 or more, under 5.00
        r = rates[(day[:7], cur)]
        hit = [n for n in range(200, 700) if Decimal("4.995") <= s3._units(cur, n) * r < Decimal("5.00")]
        if hit:
            add("m-round", at(day + "T10:00:00+00:00"), cur, net=s3._units(cur, hit[0]))       # rounds up to 5.00: counts
            break
    add("m-ann-tiny", at("2026-01-08T10:00:00+00:00"), "USD", "annual", net=Decimal("4.50"))   # does not count
    add("m-q-tiny", at("2026-02-02T10:00:00+00:00"), "USD", "quarterly", net=Decimal("4.80"))  # does not count
    add("m-q-ok", at("2026-02-09T10:00:00+00:00"), "USD", "quarterly", net=Decimal("5.00"))    # counts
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
    # planted: internal customers
    add("x-int1", at("2026-01-20T10:00:00+00:00"), "USD", kind="internal")
    add("x-int2", at("2026-02-18T10:00:00+01:00"), "EUR", kind="internal")
    add("x-int3", at("2026-03-11T10:00:00+00:00"), "GBP", kind="internal")
    # planted: test accounts, either side of 2026-02-15 00:00 UTC
    add("x-test1", at("2026-01-26T10:00:00+00:00"), "USD", kind="test")         # before: counts
    add("x-test2", at("2026-02-23T10:00:00+09:00"), "JPY", kind="test")         # after: does not count
    add("x-test3", at("2026-03-16T10:00:00+00:00"), "EUR", kind="test")         # after
    add("x-test-before", at("2026-02-14T22:00:00-05:00"), "USD", kind="test")   # 02-15 03:00 UTC: does not count (local 02-14)
    add("x-test-after", at("2026-02-15T04:00:00+09:00"), "JPY", kind="test")    # 02-14 19:00 UTC: counts (local 02-15)
    add("x-test-exact", at("2026-02-15T00:00:00+00:00"), "EUR", kind="test")    # the instant itself: does not count
    add("x-test-dec", at("2025-12-10T10:00:00+00:00"), "GBP", "annual", kind="test")   # before: counts, and spreads into Q1
    add("x-test-q", at("2026-01-05T10:00:00+00:00"), "USD", "quarterly", kind="test")  # before: counts, 3 parts
    # planted: invoice ids that come back, each correction after the row it corrects
    add("d1", at("2026-01-12T10:00:00+00:00"), "USD", status="open", dups=[{"status": "paid"}])
    add("d2", at("2026-02-12T10:00:00+01:00"), "EUR", dups=[{"status": "void"}])
    add("d3", at("2026-03-13T10:00:00+00:00"), "GBP", dups=[{}])
    add("d4", at("2026-02-19T10:00:00-05:00"), "USD", dups=[{"net_factor": Decimal("0.8")}])
    add("d5", at("2026-03-30T10:00:00+00:00"), "USD", dups=[{"dt": at("2026-04-02T09:00:00+00:00")}])
    add("d6", at("2026-01-28T10:00:00+00:00"), "EUR", status="draft", dups=[{"status": "open"}, {"status": " Paid "}])
    add("d7", at("2026-02-02T10:00:00+00:00"), "USD", status="void", dups=[{"status": "paid"}])
    add("d8", at("2026-03-06T10:00:00+00:00"), "EUR", dups=[{"status": "void"}])
    add("d9", at("2026-02-21T10:00:00+00:00"), "USD", net=Decimal("2400.00"), dups=[{"net_factor": Decimal("0.001")}])   # corrected to 2.40
    add("d10", at("2026-03-02T10:00:00+00:00"), "USD", "quarterly", dups=[{"plan": "monthly"}])                          # quarterly, then monthly
    # planted: invoices that credit notes are written for
    add("c-dec25-usd", at("2025-12-12T10:00:00+00:00"), "USD")
    add("c-nov25-eur", at("2025-11-20T10:00:00+01:00"), "EUR")
    add("c-dec25-gbp", at("2025-12-03T10:00:00+00:00"), "GBP")
    add("c-feb26-eur", at("2026-02-16T10:00:00+01:00"), "EUR")
    add("c-feb26-usd", at("2026-02-10T10:00:00-05:00"), "USD")
    add("c-sep25-old", at("2025-09-15T10:00:00+00:00"), "USD")
    add("c-cap1", at("2026-01-12T10:00:00+00:00"), "USD")
    add("c-cap2", at("2025-12-12T10:00:00+01:00"), "EUR")
    add("c-cap3", at("2025-10-20T10:00:00+00:00"), "USD", "annual")
    add("c-cap4", at("2026-01-20T10:00:00+09:00"), "JPY")
    add("c-cap5", at("2026-02-03T10:00:00+00:00"), "GBP", "quarterly")
    add("c-neg", at("2026-01-05T10:00:00+00:00"), "USD")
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
        return [i["id"], i["cust"]["id"], s3._ts_text(o.get("dt", i["dt"])), i["cur"], s3._amount_text(i["cur"], net + tax),
                s3._amount_text(i["cur"], tax), o.get("status", i["status"]), o.get("plan", i["plan"])]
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

    def credit(tag, text, frac=None, amount=None, inv_id=None, label=None):
        i = by_tag[tag] if tag else None
        dt = at(text)
        cur = i["cur"] if i else "EUR"
        if amount is None:
            amount = (i["net"] * Decimal(str(frac))).quantize(smallest(cur), rounding=ROUND_HALF_UP)
        elif isinstance(amount, tuple):   # an exact half cent at the rate of the month it will be applied in
            hi = int(i["net"] * Decimal("0.5")) if cur == "JPY" else int(i["net"] * 50)
            amount = s3._find_tie(rates[(month_of(dt), cur)], cur, rng, 1000, max(hi, 1100), even=amount[1])
        credits.append({"dt": dt, "inv": inv_id or i["id"], "amount": amount, "cur": cur, "tag": label or tag})

    credit("c-dec25-usd", "2026-01-25T09:00:00+00:00", 0.4)         # before the change: 2025-12, so no effect in the quarter
    credit("c-nov25-eur", "2026-02-14T10:00:00+01:00", 0.3)         # after it: its own month, 2026-02
    credit("c-dec25-gbp", "2026-01-31T23:30:00-05:00", 0.25)        # 2026-02-01 04:30 UTC: the new rule, 2026-02
    credit("t-jan-eur", "2026-03-10T10:00:00+00:00", 0.5)           # a January invoice credited in March
    credit("c-feb26-usd", "2026-02-20T10:00:00-05:00", 0.2)
    credit("c-feb26-eur", "2026-03-22T10:00:00+01:00", 0.35)
    credit("s-void", "2026-03-15T10:00:00+00:00", 0.5)              # a void invoice: ignored
    credit("x-int2", "2026-03-02T10:00:00+00:00", 0.5)              # an internal customer: ignored
    credit("x-test3", "2026-03-20T10:00:00+00:00", 0.5)             # a test account after the date: ignored
    credit(None, "2026-02-27T10:00:00+00:00", amount=Decimal("125.00"), inv_id="INV-99999")   # no such invoice: ignored
    credit("a-2025-09", "2026-03-05T10:00:00+00:00", 0.3)           # an annual invoice: once, in 2026-03
    credit("d7", "2026-02-25T10:00:00+00:00", 0.5)                  # void, then paid: counts
    credit("d8", "2026-03-09T10:00:00+00:00", 0.5)                  # paid, then void: ignored
    credit("t-jan-jpy", "2026-03-12T10:00:00+09:00", amount=("tie", True))   # an exact half cent at March's rate
    credit("c-sep25-old", "2025-10-10T10:00:00+00:00", 0.2)         # 2025: no effect in the quarter
    credit("a-2026-02", "2026-03-18T10:00:00+00:00", 0.1)
    credit("s-Paid", "2026-01-20T10:00:00+00:00", 0.1)
    credit("x-test1", "2026-02-10T10:00:00+00:00", 0.3)             # a test account before the date: counts
    credit("m-499", "2026-03-06T10:00:00+00:00", 0.5)               # an invoice under 5.00: ignored
    credit("m-gbp", "2026-03-20T10:00:00+00:00", 0.5)               # an invoice just over 5.00 dollars: counts
    credit("q-2026-01", "2026-03-11T10:00:00+00:00", 0.25)          # a quarterly invoice: once, in 2026-03
    credit("c-cap1", "2026-02-10T10:00:00+00:00", 0.6, label="c-cap1-a")    # 0.6 of the net, in February
    credit("c-cap1", "2026-03-10T10:00:00+00:00", 0.7, label="c-cap1-b")    # 0.7: only 0.4 is left, in March
    credit("c-cap2", "2026-01-25T10:00:00+01:00", 0.8, label="c-cap2-a")    # before the change: 2025-12, outside the quarter
    credit("c-cap2", "2026-02-20T10:00:00+01:00", 0.5, label="c-cap2-b")    # only 0.2 is left, in February
    credit("c-cap3", "2026-01-10T10:00:00+00:00", 0.6, label="c-cap3-a")    # an annual invoice, applied in 2025-10
    credit("c-cap3", "2026-03-10T10:00:00+00:00", 0.6, label="c-cap3-b")    # only 0.4 is left, in March
    credit("c-cap4", "2026-02-09T10:00:00+09:00", 0.5, label="c-cap4-a")    # yen
    credit("c-cap4", "2026-02-24T10:00:00+09:00", 0.5, label="c-cap4-b")    # the rest of the net
    credit("c-cap4", "2026-03-14T10:00:00+09:00", 0.2, label="c-cap4-c")    # nothing is left: 0
    credit("c-cap5", "2026-03-03T10:00:00+00:00", 1.4, label="c-cap5")      # more than the whole net: the net
    credit("c-neg", "2026-02-12T10:00:00+00:00", amount=Decimal("-45.00"), label="c-neg-a")   # ignored (it would add revenue)
    credit("c-neg", "2026-02-13T10:00:00+00:00", amount=Decimal("0.00"), label="c-neg-b")     # ignored
    credit("c-neg", "2026-03-04T10:00:00+00:00", 0.2, label="c-neg-c")                        # counts
    pool = [i for i in invoices if i["tag"] == "bulk" and i["status"] in ("paid", "Paid") and i["cust"]["kind"] == "normal"
            and "2025-11" <= month_of(i["dt"]) <= "2026-03"]
    for i in rng.sample(pool, AU4_RANDOM_CREDITS):   # and a few more, on invoices picked at random
        later = i["dt"].astimezone(UTC) + timedelta(days=rng.randint(1, 70), hours=rng.randint(0, 20))
        frac = Decimal("0.15") + Decimal("0.05") * rng.randint(0, 6)
        credits.append({"dt": later.astimezone(i["dt"].tzinfo), "inv": i["id"], "cur": i["cur"], "tag": None,
                        "amount": (i["net"] * frac).quantize(smallest(i["cur"]), rounding=ROUND_HALF_UP)})
    credits.sort(key=lambda c: c["dt"].astimezone(UTC))
    # the two credit notes of the first capped invoice are written the other way round in the file
    ia, ib = [k for k, c in enumerate(credits) if c["tag"] in ("c-cap1-a", "c-cap1-b")]
    credits[ia], credits[ib] = credits[ib], credits[ia]
    crows = [["CN-%04d" % (5001 + n), c["inv"], s3._ts_text(c["dt"]), s3._amount_text(c["cur"], c["amount"])]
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
                                   [[m, cur, "%s" % rates[(m, cur)]] for m in AU4_MONTHS for cur in ("EUR", "GBP", "JPY")]),
        "docs/DATA_DICTIONARY.md": AU4_DICTIONARY, "docs/CHANGELOG.md": AU4_CHANGELOG}
    info = {"invoices": dict((t, i["id"]) for t, i in by_tag.items()),
            "credits": dict((c["tag"], r[0]) for c, r in zip(credits, crows) if c["tag"]),
            "invoice_rows": len(main) + len(fixes), "credit_rows": len(crows)}
    return files, info


# ---- the grader: the same eight figures, the same reading of a reply, the mistakes of this suite

def make_grade_audit4(files):
    """The grader of the audit task: (passed, checks, note), the checks being AU4_CHECKS."""
    want = s3.au_vector(audit_reference4(files))
    known = {}

    def vec(flags):
        key = tuple(sorted(flags))
        if key not in known:
            known[key] = s3.au_vector(audit_reference4(files, flags))
        return known[key]

    def matches(v, got):
        return all(s3.au_close(g, x, i == 0) for i, (g, x) in enumerate(zip(got, v)))

    def diagnose(got):
        names = list(AU4_FLAGS)
        for k in (1, 2):
            hits = []
            for i, a in enumerate(names):
                for b in ([None] if k == 1 else names[i + 1:]):
                    if matches(vec([a] if b is None else [a, b]), got):
                        hits.append([a] if b is None else [a, b])
            if hits:
                return "its figures match this mistake: " + "; and ".join(AU4_FLAGS[n] for n in hits[0]) + (
                    " (or %d other combination(s) with the same figures)" % (len(hits) - 1) if len(hits) > 1 else "")
        return None

    def grade(root, text):
        checks = dict((k, False) for k in AU4_CHECKS)
        try:
            got = s3.au_parse(text)
            if got is None:
                return False, checks, "the reply holds no JSON answer"
            checks["answer_found"] = True
            for i, name in enumerate(AU4_FIELDS):
                checks[name] = s3.au_close(got[i], want[i], i == 0)
            bad = [n for n in AU4_FIELDS if not checks[n]]
            if not bad:
                return True, checks, ""
            note = "%d of %d figures right; wrong or missing: %s" % (len(AU4_FIELDS) - len(bad), len(AU4_FIELDS), ", ".join(bad))
            if all(g is not None for g in got):
                why = diagnose(got)
                if why:
                    note += "; " + why
            return False, checks, note
        except Exception as e:   # a grader never takes the run's measurements down with it
            return False, checks, "grader error: %s: %s" % (type(e).__name__, e)
    return grade


# ================================================================== the three tasks

def tasks():
    """name -> task, in the shape evaluator.bench_tasks() uses. All three are `spare` (not in `--tasks all`) and name the
    suite v3 task they re-make in `remake_of`. A grader returns (passed, checks, note)."""
    out = {}
    files, _info = audit_files4()
    out["definition-audit-v4"] = {
        "level": 4, "spare": True, "remake_of": "definition-audit", "prompt": AU4_PROMPT, "files": files, "allow": AUDIT_TOOLS,
        "grade": make_grade_audit4(files),
        "kind": "checked: audit a quarter of revenue from invoices, credit notes and rates under a 16-rule data dictionary and "
                "a changelog (the audit of definition-audit, 2.5 times larger, five more rules); eight figures exact to the cent"}
    out["bugfix-library-v4"] = {
        "level": 5, "spare": True, "remake_of": "bugfix-library", "prompt": s3.BL_PROMPT, "files": bl4_files(), "allow": TOOLS,
        "grade": grade_bugfix_library4, "checks_on_error": True,
        "kind": "checked: fix eighteen seeded bugs in a package of nine files from its README (two show in the visible tests); "
                "twenty-one hidden checks"}
    cfiles = csv4_files()
    out["csv-merge-notools-v4"] = {
        "level": 6, "spare": True, "remake_of": "csv-merge-notools", "prompt": csv4_prompt(cfiles), "files": {},
        "allow": None, "grade": make_grade_csv4(cfiles),
        "kind": "checked, no tools: three CSV files of 180 rows pasted into the prompt, the revenue of each of six regions "
                "worked out by hand; six figures exact to the cent"}
    for t in out.values():
        t["suite"] = SUITE
    return out


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--group":
        _harness(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        print(__doc__)
