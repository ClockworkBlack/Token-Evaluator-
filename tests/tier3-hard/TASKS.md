# Twelve tasks

Write ONE file named `answers.py`. It holds corrected functions for the three packages of part A and a dict `ANSWERS` for the other nine tasks. Do not run code and do not use any tool.

## Part A. Three small Python packages with bugs

Each package is a folder of flat modules that import each other by name (`import money`). The README of a package is its contract. For each package, answer with corrected functions, as described in "Format of answers.py" at the end. The hidden tests run each function from your corrected package on its own, in a fresh process.

### A1. Invoice package

The test below fails. Make every function in this package do what its README says. Hidden tests check each function against its README.

#### README.md

```markdown
# invoice package

All amounts are integer cents. A line is a pair `(cents, rate_pct)`; `cents` may be negative
(a credit note). `rate_pct` and `discount_pct` are percentages given as int or Decimal, never float.
Modules are flat files that import each other by name (`import money`).

## money.py
- `to_cents(text)`: parse a plain decimal string into integer cents, exactly, however many digits it
  has ("12.5" gives 1250, "-3.07" gives -307). Plain means: an optional `-`, digits, and optionally a
  `.` with one or two digits; spaces around the text are allowed. Anything else raises ValueError.
- `round_half_away(x)`: round a Decimal of any size to an int. Exact halves go away from zero
  (2.5 gives 3, -2.5 gives -3).
- `format_cents(cents)`: text with thousands commas and two decimals ("-1,234.56" for -123456).

## tax.py
- `rate_for(category)`: the percent rate of a category name in `RATES`. Names are matched after
  removing surrounding spaces and lower-casing (`" Standard "` is `standard`); an unknown name raises ValueError.
- `line_tax(cents, rate_pct)`: the tax on one line in cents, rounded with `money.round_half_away`.
  Exact halves go away from zero, for negative lines too.
- `tax_for_category(cents, category)`: `line_tax` at the category's rate.
- `describe(cents, rate_pct)`: the text `<line_tax formatted with money.format_cents> at <rate_pct>%`, for example `0.03 at 1%`.

## invoice.py
- `discounted_net(cents, discount_pct)`: the line's amount after the discount, rounded with
  `money.round_half_away`. A negative line (a credit note) is never discounted: its discounted net
  is `cents` unchanged.
- `breakdown(lines, discount_pct=0)`: a list of `(net, tax)` per line, in order. `net` is the
  discounted net; `tax` is the tax on that discounted net.
- `total(lines, discount_pct=0)`: the discount applies to each line's net amount before tax, and each
  discounted net is rounded with `money.round_half_away` (credit notes are not discounted, see
  `discounted_net`). Tax is computed per line on the discounted net. The total is the sum over lines of (discounted net + tax). An empty list gives 0.
- `round_total(cents, step)`: `cents` rounded to the nearest multiple of `step` cents, exact halves
  away from zero (250 with step 500 gives 500, -250 gives -500). `step` must be a positive int, otherwise ValueError.

## report.py
- `render(lines, discount_pct=0)`: a text invoice, one row per line (position, net, tax, line total,
  each formatted with `money.format_cents`) followed by a `TOTAL` row. The `TOTAL` row equals
  `invoice.total(lines, discount_pct)`.
- `csv(lines, discount_pct=0)`: the text `line,net,tax,total`, then one text line per invoice line
  with its position (from 1), net, tax and line total in cents as plain decimals with two decimals,
  a leading `-` for negatives and no thousands commas (`-1234.56`). Lines are joined with `\n`, with no trailing newline.

## summary.py
- `rate_key(rate_pct)`: the rate as text with no trailing zeros and no exponent: `5` for `5`,
  `Decimal("5.0")` and `Decimal("5.00")`, `8.25` for `Decimal("8.250")`, `20` for `Decimal("20")`.
- `by_rate(lines, discount_pct=0)`: a dict from `rate_key` of the line's rate to `(net, tax)`. Lines
  whose rates are equal as numbers share one entry. `net` is the sum of the lines' discounted nets
  (`invoice.discounted_net`); `tax` is the sum of the lines' individual taxes (`tax.line_tax` on each
  discounted net, rounded line by line), not the tax of the summed net. An empty list gives `{}`.
- `top_rate(lines, discount_pct=0)`: the `rate_key` of the entry of `by_rate` with the largest tax;
  when two entries have equal tax, the one with the numerically larger rate. An empty list gives `None`.
```

#### money.py

```python
import re
from decimal import Decimal, ROUND_HALF_UP

_PLAIN = re.compile(r"^-?[0-9]+(\.[0-9]{1,2})?$")


def to_cents(text):
    """Parse text into integer cents."""
    text = text.strip()
    if not _PLAIN.match(text):
        raise ValueError("not a money amount: %r" % text)
    return int(Decimal(text) * 100)


def round_half_away(x):
    """Round a Decimal to an int."""
    return int(x.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def format_cents(cents):
    """Format integer cents as text."""
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(cents), 100)
    return "%s%s.%02d" % (sign, "{:,}".format(whole), frac)
```

#### tax.py

```python
from decimal import Decimal

import money

RATES = {
    "standard": Decimal("20"),
    "reduced": Decimal("5"),
    "zero": Decimal("0"),
}


def rate_for(category):
    """Look up the percent rate of a category."""
    try:
        return RATES[category]
    except KeyError:
        raise ValueError("unknown category: %s" % category)


def line_tax(cents, rate_pct):
    """Tax on one line."""
    return round(cents * rate_pct / 100)


def tax_for_category(cents, category):
    """Tax on one line at a category rate."""
    return line_tax(cents, rate_for(category))


def describe(cents, rate_pct):
    """One-line description of a line's tax."""
    return "%s at %s%%" % (money.format_cents(line_tax(cents, rate_pct)), rate_pct)
```

#### invoice.py

```python
from decimal import Decimal

import money
import tax


def discounted_net(cents, discount_pct):
    """Amount of one line after the discount."""
    return money.round_half_away(Decimal(cents) * (100 - Decimal(discount_pct)) / 100)


def breakdown(lines, discount_pct=0):
    """Net and tax of every line."""
    rows = []
    for cents, rate_pct in lines:
        net = discounted_net(cents, discount_pct)
        rows.append((net, tax.line_tax(net, rate_pct)))
    return rows


def total(lines, discount_pct=0):
    """Invoice total in cents."""
    gross = 0
    for cents, rate_pct in lines:
        gross += cents + tax.line_tax(cents, rate_pct)
    return gross * (100 - discount_pct) // 100


def round_total(cents, step):
    """Round a total to a multiple of step."""
    return round(cents / step) * step
```

#### summary.py

```python
from decimal import Decimal

import invoice
import tax


def rate_key(rate_pct):
    """Text key of a rate."""
    return str(rate_pct)


def by_rate(lines, discount_pct=0):
    """Net and tax per rate."""
    groups = {}
    for cents, rate_pct in lines:
        net = invoice.discounted_net(cents, discount_pct)
        row = groups.setdefault(rate_key(rate_pct), [0, 0])
        row[0] += net
    for key, row in groups.items():
        row[1] = tax.line_tax(row[0], Decimal(key))
    return dict((key, tuple(row)) for key, row in groups.items())


def top_rate(lines, discount_pct=0):
    """Rate with the largest tax."""
    groups = by_rate(lines, discount_pct)
    if not groups:
        return None
    return max(groups, key=lambda key: groups[key][1])
```

#### report.py

```python
import invoice
import money


def _row(label, net, tax_amount):
    return "%-6s %12s %12s %12s" % (
        label,
        money.format_cents(net),
        money.format_cents(tax_amount),
        money.format_cents(net + tax_amount),
    )


def render(lines, discount_pct=0):
    """Render a text invoice."""
    rows = invoice.breakdown(lines, discount_pct)
    out = ["%-6s %12s %12s %12s" % ("LINE", "NET", "TAX", "TOTAL")]
    for i, (net, tax_amount) in enumerate(rows, 1):
        out.append(_row(str(i), net, tax_amount))
    out.append(_row("TOTAL", sum(n for n, _ in rows), sum(t for _, t in rows)))
    return "\n".join(out)


def csv(lines, discount_pct=0):
    """Render the invoice as CSV."""
    out = ["line,net,tax,total"]
    for i, (net, tax_amount) in enumerate(invoice.breakdown(lines, discount_pct), 1):
        out.append("%d,%s,%s,%s" % (i, money.format_cents(net), money.format_cents(tax_amount),
                                    money.format_cents(net + tax_amount)))
    return "\n".join(out)
```

#### test_visible.py

```python
import unittest

import invoice


class InvoiceTest(unittest.TestCase):
    def test_discount_applies_to_each_line(self):
        lines = [(1999, 20), (505, 20)]
        self.assertEqual(invoice.total(lines, 10), 2705)


if __name__ == "__main__":
    unittest.main()
```

Output of `python3 -m unittest test_visible` run in the package folder:

```text
F
======================================================================
FAIL: test_discount_applies_to_each_line (test_visible.InvoiceTest)
----------------------------------------------------------------------
AssertionError: 2704 != 2705

----------------------------------------------------------------------
Ran 1 test

FAILED (failures=1)
```

### A2. Failed-login window package

The test below fails. Make every function in this package do what its README says. Hidden tests check each function against its README.

#### README.md

```markdown
# failed-login window package

Events are dicts `{"user": str, "ts": str, "status": str}`. `ts` is an ISO 8601 timestamp that
carries a numeric UTC offset, for example `2027-03-14T09:30:00+05:30` or `2027-03-14T09:30:00+00:00`;
a `ts` with no offset, such as `2027-03-14T09:30:00`, means UTC. `status` is compared exactly: only the
text `FAILED` is a failure. All window bounds and datetime arguments are aware datetimes. No function
changes its arguments. Modules are flat files that import each other by name (`import parse`).

## parse.py
- `parse_ts(s)`: an aware datetime in UTC for the instant `s` names. Its `utcoffset()` equals
  `timedelta(0)`, and `parse_ts("2027-03-14T09:30:00+05:30")` is 04:00 on the same day in UTC.
- `parse_line(line)`: parse `user,ts,status` into an event dict. Each field is stripped of surrounding
  spaces. A line that does not have exactly three fields, or that has a field that is empty after
  stripping, raises ValueError.
- `parse_lines(text)`: the events of a multi-line text; blank lines and lines whose first non-space
  character is `#` are skipped.

## window.py
- `in_window(t, start, end)`: half-open, `start <= t < end`.
- `day_window(day)`: for a date string `YYYY-MM-DD`, the pair `(start, end)` of aware UTC datetimes at
  00:00 of that day and 00:00 of the next day.
- `overlaps(a_start, a_end, b_start, b_end)`: True when the two half-open windows share an instant.
  A window whose start is not before its end is empty and overlaps nothing.
- `merge(windows)`: `windows` is a list of `(start, end)` pairs in any order. Returns the shortest list
  of disjoint non-empty windows that covers the same instants, sorted by start. Windows that overlap
  or touch (one's end equals the other's start) become one window. Empty windows are dropped.
- `bucket(t, size_minutes)`: the aware UTC start of the bucket that holds `t`. Buckets are
  `size_minutes` long and are counted from 00:00 of `t`'s UTC day (so the last bucket of a day may be
  shorter); `t` may have any offset. `size_minutes` must be an int from 1 to 1440, otherwise ValueError.

## report.py
- `failed_users(events, start, end)`: the sorted list of distinct users with at least one FAILED event
  in the window. Names are sorted in plain code-point order (Python's default string sort), so `"Zed"`
  comes before `"alice"`. Each call is independent of every earlier call.
- `failure_counts(events, start, end)`: a dict of user to the number of FAILED events in the window.
- `top_users(events, start, end, n=3)`: the `n` users with the most FAILED events in the window, most
  first; users with equal counts are ordered by name in plain code-point order.
- `failed_on_day(events, day)`: `failed_users` for the UTC day `day` (`YYYY-MM-DD`).
- `bursts(events, gap_minutes)`: a dict of user to the number of bursts of FAILED events. The events
  may be in any order. Take a user's FAILED events in time order: the first starts a burst, and each
  later one continues the burst when it is at most `gap_minutes` after the user's previous FAILED
  event (exactly `gap_minutes` continues it), otherwise it starts a new burst. Users with no FAILED event are absent.
```

#### parse.py

```python
from datetime import datetime, timezone


def parse_ts(s):
    """Parse a timestamp."""
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


def parse_line(line):
    """Parse one log line."""
    user, ts, status = [part.strip() for part in line.strip().split(",")]
    return {"user": user, "ts": ts, "status": status}


def parse_lines(text):
    """Parse a multi-line log."""
    events = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        events.append(parse_line(stripped))
    return events
```

#### window.py

```python
from datetime import datetime, timedelta, timezone


def in_window(t, start, end):
    """Is t inside the window."""
    return start <= t <= end


def day_window(day):
    """The UTC window of one day."""
    first = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return first, first + timedelta(days=1)


def overlaps(a_start, a_end, b_start, b_end):
    """Do two windows share an instant."""
    return a_start < b_end and b_start < a_end


def merge(windows):
    """Join overlapping windows."""
    out = []
    for start, end in windows:
        if out and start < out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out


def bucket(t, size_minutes):
    """Start of the bucket holding t."""
    return t.replace(minute=t.minute - t.minute % size_minutes, second=0, microsecond=0)
```

#### report.py

```python
from datetime import timedelta

import parse
import window


def failed_users(events, start, end, seen=set()):
    """Users with a failure in the window."""
    for event in events:
        if event["status"] != "FAILED":
            continue
        if window.in_window(parse.parse_ts(event["ts"]), start, end):
            seen.add(event["user"])
    return sorted(seen, key=str.lower)


def failure_counts(events, start, end):
    """Failures per user in the window."""
    counts = {}
    for event in events:
        if event["status"] != "FAILED":
            continue
        if window.in_window(parse.parse_ts(event["ts"]), start, end):
            counts[event["user"]] = counts.get(event["user"], 0) + 1
    return counts


def top_users(events, start, end, n=3):
    """Users with the most failures."""
    counts = failure_counts(events, start, end)
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [user for user, _ in ranked[:n]]


def failed_on_day(events, day):
    """Users with a failure on one UTC day."""
    start, end = window.day_window(day)
    return failed_users(events, start, end)


def bursts(events, gap_minutes):
    """Number of bursts of failures per user."""
    counts = {}
    last = {}
    for event in sorted(events, key=lambda e: e["ts"]):
        if event["status"] != "FAILED":
            continue
        t = parse.parse_ts(event["ts"])
        user = event["user"]
        if user not in last or t - last[user] >= timedelta(minutes=gap_minutes):
            counts[user] = counts.get(user, 0) + 1
        last[user] = t
    return counts
```

#### test_visible.py

```python
import unittest
from datetime import datetime

import report


def at(text):
    return datetime.fromisoformat(text)


class WindowTest(unittest.TestCase):
    def test_event_at_the_end_is_outside(self):
        events = [
            {"user": "alice", "ts": "2027-03-14T10:00:00+00:00", "status": "FAILED"},
            {"user": "bob", "ts": "2027-03-14T11:00:00+00:00", "status": "FAILED"},
            {"user": "carol", "ts": "2027-03-14T10:30:00+00:00", "status": "OK"},
        ]
        start = at("2027-03-14T09:00:00+00:00")
        end = at("2027-03-14T11:00:00+00:00")
        self.assertEqual(report.failed_users(events, start, end), ["alice"])


if __name__ == "__main__":
    unittest.main()
```

Output of `python3 -m unittest test_visible` run in the package folder:

```text
F
======================================================================
FAIL: test_event_at_the_end_is_outside (test_visible.WindowTest)
----------------------------------------------------------------------
AssertionError: Lists differ: ['alice', 'bob'] != ['alice']

First list contains 1 additional elements.
First extra element 1:
'bob'

- ['alice', 'bob']
+ ['alice']

----------------------------------------------------------------------
Ran 1 test

FAILED (failures=1)
```

### A3. Stock reservation package

The test below fails. Make every function in this package do what its README says. Hidden tests check each function against its README.

#### README.md

```markdown
# stock reservation package

A store keeps `store.data`, a dict of `sku -> {"on_hand": int, "reserved": int}`. The units a customer
can still reserve are `on_hand - reserved` (the units available). Modules are flat files that import
each other by name.

## store.py
- `OutOfStock`: the exception raised when a reservation asks for more units than are available.
- `Store(data=None)`: builds a store from a dict of the shape above (`reserved` may be missing and then
  means 0). The store keeps its own copy of what it was given. If any `on_hand` or `reserved` is not
  an int that is at least 0, or any `reserved` is greater than its `on_hand`, raises ValueError.
- `Store.add_stock(sku, qty)`: adds `qty` to `on_hand`, creating the sku if needed. `qty` must be a
  positive int, otherwise ValueError and nothing changes.
- `Store.available(sku)`: `on_hand - reserved` of the sku.
- `Store.snapshot()`: an independent copy of the data. Later changes to the store, including changes to
  `reserved` counts, never change a snapshot.
- `Store.restore(snap)`: replaces the store's data with a copy of `snap`. The snapshot stays independent
  and can be restored again.

## txn.py
- `Transaction(store)`: a context manager. On enter it takes a snapshot of the store. When the block
  raises an exception it restores the snapshot and lets the exception propagate to the caller, whatever
  its type. When the block ends normally the changes stay. A Transaction object can be used again.
  Transactions may be nested: a failed inner block restores only the state at its own entry.

## orders.py
- `reserve(store, sku, qty)`: adds `qty` to the sku's `reserved` count. Raises `OutOfStock` if `qty` is
  greater than the units available (reserving exactly the available units is allowed). `qty` must be a
  positive int, otherwise ValueError. An unknown sku raises KeyError.
- `release(store, sku, qty)`: subtracts `qty` from `reserved`. `qty` must be a positive int, otherwise
  ValueError (checked before the sku, as in `reserve`); an unknown sku raises KeyError. Releasing more
  than is reserved raises ValueError and changes nothing.
- `place(store, lines)`: `lines` is a list of `(sku, qty)`. Reserves every line inside one Transaction,
  all or nothing: if any line fails, no line stays reserved and the exception propagates to the caller.
  Returns the total number of units reserved (0 for no lines).
- `cancel(store, lines)`: releases every line inside one Transaction, all or nothing, with the same
  rules as `release`. Returns the total number of units released.
- `transfer(store, src, dst, qty)`: moves `qty` units of `on_hand` from sku `src` to sku `dst`. The
  checks run in this order, and any failure changes nothing: `qty` must be a positive int, otherwise
  ValueError; an unknown `src` or `dst` raises KeyError (`src` first); `qty` greater than the units
  available of `src` raises `OutOfStock`.
- `spread(qty, parts)`: a list of `parts` ints that sum to `qty`, whose sizes differ by at most 1, the
  larger ones first (`spread(7, 3)` is `[3, 2, 2]`). `qty` must be an int that is at least 0 and
  `parts` a positive int, otherwise ValueError.

## report.py
- `shortfalls(store, lines)`: a dict of sku to the number of units missing for `lines`
  (the qty summed per sku, minus the units available), only for skus that are short. A sku the store
  does not know has 0 units available, so its whole quantity is short. It changes nothing.
- `low_stock(store, threshold)`: the sorted list of skus whose available units are at most `threshold`.
- `reserved_percent(store)`: a dict of sku to the whole percent of its `on_hand` that is reserved,
  with exact halves rounded up (1 reserved of 8 on hand is 13); 0 for a sku with `on_hand` 0.
```

#### store.py

```python
class OutOfStock(Exception):
    """Raised when a reservation cannot be met."""


class Store:
    def __init__(self, data=None):
        self.data = {}
        for sku, row in (data or {}).items():
            self.data[sku] = {
                "on_hand": row["on_hand"],
                "reserved": row.get("reserved", 0),
            }

    def add_stock(self, sku, qty):
        """Add units on hand."""
        row = self.data.setdefault(sku, {"on_hand": 0, "reserved": 0})
        row["on_hand"] += qty

    def available(self, sku):
        """Units still free."""
        row = self.data[sku]
        return row["on_hand"] - row["reserved"]

    def snapshot(self):
        """Copy the data."""
        return dict(self.data)

    def restore(self, snap):
        """Put a copy back."""
        self.data = {sku: dict(row) for sku, row in snap.items()}
```

#### txn.py

```python
class Transaction:
    def __init__(self, store):
        self.store = store
        self.snap = None

    def __enter__(self):
        self.snap = self.store.snapshot()
        return self.store

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None:
            self.store.restore(self.snap)
            return True
        return False
```

#### orders.py

```python
import txn
from store import OutOfStock


def reserve(store, sku, qty):
    """Reserve units of a sku."""
    if not isinstance(qty, int) or qty <= 0:
        raise ValueError("qty must be a positive int")
    row = store.data[sku]
    available = row["on_hand"] - row["reserved"]
    if available <= qty:
        raise OutOfStock(sku)
    row["reserved"] += qty


def release(store, sku, qty):
    """Release reserved units."""
    row = store.data[sku]
    if qty > row["reserved"]:
        raise ValueError("cannot release more than is reserved")
    row["reserved"] -= qty


def place(store, lines):
    """Reserve several lines."""
    with txn.Transaction(store):
        for sku, qty in lines:
            reserve(store, sku, qty)
    return sum(qty for _, qty in lines)


def cancel(store, lines):
    """Release several lines."""
    with txn.Transaction(store):
        for sku, qty in lines:
            release(store, sku, qty)
    return sum(qty for _, qty in lines)


def transfer(store, src, dst, qty):
    """Move on-hand units from one sku to another."""
    store.data[src]["on_hand"] -= qty
    store.data[dst]["on_hand"] += qty


def spread(qty, parts):
    """Split qty into parts."""
    return [qty // parts] * parts
```

#### report.py

```python
def shortfalls(store, lines):
    """Units missing per sku."""
    wanted = {}
    for sku, qty in lines:
        wanted[sku] = wanted.get(sku, 0) + qty
    missing = {}
    for sku, qty in wanted.items():
        gap = qty - store.available(sku)
        if gap > 0:
            missing[sku] = gap
    return missing


def low_stock(store, threshold):
    """Skus that are nearly sold out."""
    return sorted(sku for sku in store.data if store.available(sku) <= threshold)


def reserved_percent(store):
    """Percent of stock reserved per sku."""
    return {sku: round(row["reserved"] * 100 / row["on_hand"]) for sku, row in store.data.items()}
```

#### test_visible.py

```python
import unittest

import orders
import store


class ReserveTest(unittest.TestCase):
    def test_reserve_all_available_units(self):
        s = store.Store({"A": {"on_hand": 5, "reserved": 2}})
        orders.reserve(s, "A", 3)
        self.assertEqual(s.data["A"]["reserved"], 5)


if __name__ == "__main__":
    unittest.main()
```

Output of `python3 -m unittest test_visible` run in the package folder:

```text
F
======================================================================
FAIL: test_reserve_all_available_units (test_visible.ReserveTest)
----------------------------------------------------------------------
store.OutOfStock: A

----------------------------------------------------------------------
Ran 1 test

FAILED (failures=1)
```

## Part B. Reasoning

### B1. Mobile data overage

A plan includes 2 GB of data, where 1 GB = 1,000,000,000 bytes. Use above that is billed at $0.15 for every started block of 100 MB (1 MB = 1,000,000 bytes). A phone reports 3.2 GiB used (1 GiB = 2^30 bytes). What is the overage charge?

`ANSWERS["b1"]` is a string with two decimals and no currency sign, for example `"1.05"`.

### B2. Billing dates

A subscription bills on the 30th of each month of 2028, or on the last day of a month with fewer than 30 days. A business day is a day that is not a Saturday, not a Sunday and not one of these public holidays: 2028-01-03, 2028-02-29, 2028-03-01, 2028-05-01, 2028-05-29, 2028-07-01, 2028-07-04, 2028-09-04, 2028-11-23, 2028-12-25, 2028-12-29, 2028-12-31, 2029-01-01, 2029-01-02. If the nominal billing date is not a business day, billing moves to the next business day, even when that day is in the next month or in 2029. The payment for each billing is due on the 10th business day after the billing date (the first business day after the billing date is day 1).

List the 12 billing dates and the 12 due dates for the 12 nominal dates of 2028 (January to December), in order, as YYYY-MM-DD. List the months of 2028 (YYYY-MM) in which no billing happens (a billing date in 2029 does not count for any month of 2028). Give the number of business days from 1 January to 31 December 2028 inclusive.

`ANSWERS["b2"]` is a dict: `{"billing": [...12 strings...], "due": [...12 strings...], "empty_months": [...strings...], "business_days": 0}`. `empty_months` is an empty list if every month has a billing.

### B3. Strings with forbidden patterns

How many strings of exactly 11 letters over {A, B, C} contain none of the substrings AA, BCB, ACB, CAC, CCC, and have a first letter different from the last letter? (A substring is a run of consecutive letters; occurrences may overlap.)

`ANSWERS["b3"]` is an integer.

## Part C. Long-context questions

## Service desk export (tasks C1 to C3)

The export below is a log of ticket events from a service desk. One line is one event. Line format:

`T-04817 | 2027-03-14T09:12:44+02:00 | EU-West | sev=2 | closed | m.example | printer,wifi`

The seven fields, in order, are: ticket ID, local time with UTC offset, region, severity (`sev=1` to `sev=4`), status, owner, tags.

Definitions that apply to C1, C2 and C3:

- `status` is the event type: `opened`, `updated`, `closed` or `reopened`.
- The time is local time with its UTC offset. Compare instants in UTC, after applying the offset. "On a day" always means that UTC calendar day.
- Lines are in export order: roughly by time, with about one line in ten out of place. Do not rely on line order. No two events of one ticket share an instant.
- A ticket's state changes only on `opened`, `closed` and `reopened` events. An `updated` event never changes it. The final state of a ticket is the state after its latest such event (opened or reopened means open, closed means closed).
- A `closing event` is an event whose status is `closed`. The closer of a ticket is the `owner` on its latest closing event (latest by instant).
- `sev` and `owner` belong to the event line they are written on. A ticket stays in one region, and every owner works in one region only.
- `tags` is a comma-separated list. A ticket is tagged X if any of its events lists X as a whole item of that list.
- Count tickets by ID, once each.
- The list of merged duplicates below the export has lines `T-A -> T-B`: T-A is a duplicate of T-B. A duplicate ticket is ignored in every question: it is not counted as a ticket, and none of its events is used. T-B is counted on its own events only.

Export (820 event lines):

```
T-08543 | 2027-03-01T04:29:09+01:00 | EU-West | sev=4 | opened | m.okafor | outage,wifi
T-04497 | 2027-02-28T21:26:39-07:00 | US-West | sev=3 | opened | g.chan | password
T-03112 | 2027-03-01T07:34:05+00:00 | EU-West | sev=4 | opened | r.costa | licence,outage
T-03112 | 2027-03-01T19:38:05+00:00 | EU-West | sev=2 | updated | m.okafor | licence,outage
T-08543 | 2027-03-01T22:37:09+01:00 | EU-West | sev=4 | updated | c.dubois | outage,wifi
T-07637 | 2027-03-02T01:31:41+01:00 | EU-West | sev=2 | opened | r.costa | onboarding
T-01833 | 2027-03-01T19:24:37-08:00 | US-West | sev=2 | opened | g.chan | audit,outage
T-01833 | 2027-03-02T05:31:37-08:00 | US-West | sev=2 | updated | e.stone | audit,outage
T-07637 | 2027-03-02T15:52:41+01:00 | EU-West | sev=3 | closed | r.costa | onboarding
T-06862 | 2027-03-02T22:46:25+01:00 | EU-West | sev=2 | opened | r.costa | email
T-05551 | 2027-03-03T01:14:37+01:00 | EU-West | sev=4 | opened | s.murphy | audit
T-04993 | 2027-03-03T08:41:31+05:30 | APAC | sev=2 | opened | s.iyer | mobile
T-04497 | 2027-03-02T22:02:39-07:00 | US-West | sev=1 | closed | l.fisher | password
T-02729 | 2027-03-03T07:29:53+01:00 | EU-North | sev=2 | opened | o.larsen | audit,password
T-08543 | 2027-03-03T07:07:09+00:00 | EU-West | sev=2 | closed | s.murphy | outage,wifi
T-04592 | 2027-03-03T09:05:44+01:00 | EU-West | sev=2 | opened | l.moreau | legal-hold
T-06862 | 2027-03-03T09:59:25+01:00 | EU-West | sev=3 | updated | c.dubois | email
T-04319 | 2027-03-03T15:34:38-04:00 | US-East | sev=4 | opened | t.rivera | audit,licence
T-01833 | 2027-03-03T07:18:37-07:00 | US-West | sev=1 | updated | l.fisher | audit,outage
T-08543 | 2027-03-03T15:51:09+01:00 | EU-West | sev=2 | updated | s.murphy | outage,wifi
T-04993 | 2027-03-03T23:52:31+08:00 | APAC | sev=2 | updated | h.nguyen | mobile
T-05551 | 2027-03-03T18:56:37+00:00 | EU-West | sev=1 | closed | c.dubois | audit
T-02697 | 2027-03-04T09:30:47+02:00 | EU-North | sev=2 | opened | t.virtanen | legal_hold
T-01810 | 2027-03-04T02:49:57-05:00 | US-East | sev=4 | opened | t.rivera | email,printer
T-04993 | 2027-03-04T17:35:31+09:00 | APAC | sev=2 | updated | r.sato | mobile
T-03112 | 2027-03-04T08:53:05+00:00 | EU-West | sev=1 | closed | a.novak | licence,outage
T-02729 | 2027-03-04T02:59:53+01:00 | EU-North | sev=1 | updated | o.larsen | audit,password
T-04993 | 2027-03-04T19:42:31+08:00 | APAC | sev=2 | updated | j.lee | mobile
T-09251 | 2027-03-04T04:53:20-08:00 | US-West | sev=2 | opened | l.fisher | email,outage
T-07051 | 2027-03-04T07:02:44-08:00 | US-West | sev=2 | opened | r.young | printer
T-04319 | 2027-03-05T08:56:38-05:00 | US-East | sev=3 | updated | t.rivera | audit,licence
T-04319 | 2027-03-04T13:58:38-05:00 | US-East | sev=2 | updated | t.rivera | audit,licence
T-07637 | 2027-03-05T00:56:41+00:00 | EU-West | sev=2 | reopened | a.novak | onboarding
T-01810 | 2027-03-04T20:10:57-05:00 | US-East | sev=3 | updated | b.hughes | email,printer
T-01285 | 2027-03-04T19:10:36-07:00 | US-West | sev=3 | opened | g.chen | outage
T-04993 | 2027-03-05T11:23:31+05:30 | APAC | sev=4 | closed | p.wong | mobile
T-09437 | 2027-03-05T03:13:49-04:00 | US-East | sev=1 | opened | k.brooks | access,network,printer
T-04993 | 2027-03-04T13:56:31+09:00 | APAC | sev=3 | updated | d.kim | mobile
T-06862 | 2027-03-05T09:47:25+00:00 | EU-West | sev=3 | closed | a.novak | email
T-04592 | 2027-03-05T11:20:17+01:00 | EU-West | sev=3 | closed | p.silva | legal-hold
T-05601 | 2027-03-05T06:19:34-07:00 | US-West | sev=1 | opened | l.fisher | licence
T-06592 | 2027-03-05T07:16:23-07:00 | US-West | sev=1 | opened | g.chan | outage,wifi
T-07051 | 2027-03-05T06:17:44-08:00 | US-West | sev=3 | updated | f.ortiz | printer
T-06592 | 2027-03-06T15:44:23-07:00 | US-West | sev=4 | updated | l.fisher | outage,wifi
T-09437 | 2027-03-05T11:06:49-04:00 | US-East | sev=1 | updated | t.rivera | access,network,printer
T-07464 | 2027-03-05T20:13:08+02:00 | EU-North | sev=4 | opened | e.holm | onboarding,printer
T-05601 | 2027-03-05T13:34:34-08:00 | US-West | sev=3 | updated | l.fisher | licence
T-05601 | 2027-03-05T17:17:34-07:00 | US-West | sev=2 | updated | g.chen | licence
T-01833 | 2027-03-05T18:29:37-08:00 | US-West | sev=3 | closed | l.fisher | audit,outage
T-01285 | 2027-03-05T18:32:36-08:00 | US-West | sev=1 | updated | t.riviera | outage
T-04804 | 2027-03-06T05:09:55+02:00 | EU-North | sev=4 | opened | t.virtanen | backup,password
T-07464 | 2027-03-06T08:27:08+01:00 | EU-North | sev=1 | updated | e.holm | onboarding,printer
T-03100 | 2027-03-06T15:34:33+08:00 | APAC | sev=1 | opened | k.tanaka | outage
T-09251 | 2027-03-06T00:05:20-08:00 | US-West | sev=1 | closed | e.stone | email,outage
T-04804 | 2027-03-06T13:47:55+02:00 | EU-North | sev=2 | updated | o.larsen | backup,password
T-06592 | 2027-03-06T04:23:23-08:00 | US-West | sev=2 | updated | g.chen | outage,wifi
T-08903 | 2027-03-06T12:27:44+00:00 | EU-West | sev=1 | opened | c.dubois | email,vpn
T-02697 | 2027-03-06T14:45:14+02:00 | EU-North | sev=2 | closed | j.li | legal_hold
T-04319 | 2027-03-06T08:37:38-05:00 | US-East | sev=4 | updated | b.hughes | audit,licence
T-08398 | 2027-03-06T11:32:23-04:00 | US-East | sev=1 | opened | b.hughes | mobile,password
T-06592 | 2027-03-06T07:50:23-08:00 | US-West | sev=4 | updated | l.fisher | outage,wifi
T-01147 | 2027-03-07T18:29:00+01:00 | EU-West | sev=1 | updated | c.dubois | access,mobile,password
T-07051 | 2027-03-06T09:39:44-07:00 | US-West | sev=3 | updated | l.fisher | printer
T-07051 | 2027-03-05T16:38:44-07:00 | US-West | sev=1 | updated | e.stone | printer
T-01285 | 2027-03-06T13:59:36-07:00 | US-West | sev=4 | updated | g.chan | outage
T-06252 | 2027-03-06T15:02:13-08:00 | US-West | sev=1 | opened | g.chen | vpn,wifi
T-03100 | 2027-03-07T08:55:33+09:00 | APAC | sev=2 | updated | d.kim | outage
T-01147 | 2027-03-07T02:03:00+01:00 | EU-West | sev=2 | opened | m.okafor | access,mobile,password
T-08302 | 2027-03-09T07:42:27+05:30 | APAC | sev=4 | opened | k.tanaka | mobile,vpn
T-08903 | 2027-03-07T05:03:44+00:00 | EU-West | sev=2 | updated | s.murphy | email,vpn
T-07637 | 2027-03-07T05:12:41+00:00 | EU-West | sev=2 | closed | p.silva | onboarding
T-03100 | 2027-03-07T15:29:33+08:00 | APAC | sev=2 | updated | j.lee | outage
T-04592 | 2027-03-07T09:40:16+00:00 | EU-West | sev=2 | reopened | l.moreau | legal-hold
T-04319 | 2027-03-07T06:19:38-05:00 | US-East | sev=2 | closed | m.okoye | audit,licence
T-01810 | 2027-03-07T06:21:57-05:00 | US-East | sev=4 | closed | k.brooks | email,printer
T-01285 | 2027-03-07T04:27:36-07:00 | US-West | sev=1 | updated | f.ortiz | outage
T-08398 | 2027-03-07T08:17:23-04:00 | US-East | sev=4 | updated | t.rivera | mobile,password
T-09483 | 2027-03-07T22:04:27+08:00 | APAC | sev=2 | opened | r.sato | outage
T-01147 | 2027-03-07T15:47:00+01:00 | EU-West | sev=3 | updated | m.okafor | access,mobile,password
T-09437 | 2027-03-07T10:24:49-05:00 | US-East | sev=4 | updated | m.okoye | access,network,printer
T-07464 | 2027-03-07T17:19:08+01:00 | EU-North | sev=2 | closed | o.larsen | onboarding,printer
T-06488 | 2027-03-08T11:38:55+00:00 | EU-West | sev=3 | updated | p.silva | hardware,onboarding
T-08789 | 2027-03-07T18:58:06+01:00 | EU-North | sev=2 | opened | o.larsen | hardware,password,vpn
T-01147 | 2027-03-07T18:45:00+00:00 | EU-West | sev=3 | updated | a.novak | access,mobile,password
T-05601 | 2027-03-07T11:06:34-08:00 | US-West | sev=3 | closed | g.chen | licence
T-06592 | 2027-03-05T22:16:23-07:00 | US-West | sev=1 | updated | g.chen | outage,wifi
T-07051 | 2027-03-07T08:05:44-07:00 | US-West | sev=2 | updated | l.fisher | printer
T-02465 | 2027-03-08T04:27:35+08:00 | APAC | sev=3 | opened | k.tanaka | access,password,printer
T-09483 | 2027-03-08T07:21:27+08:00 | APAC | sev=1 | updated | s.iyer | outage
T-09437 | 2027-03-07T19:32:49-04:00 | US-East | sev=3 | updated | n.patel | access,network,printer
T-06252 | 2027-03-07T16:52:13-07:00 | US-West | sev=3 | updated | g.chan | vpn,wifi
T-08789 | 2027-03-08T19:25:06+02:00 | EU-North | sev=2 | updated | t.virtanen | hardware,password,vpn
T-01147 | 2027-03-08T00:32:00+00:00 | EU-West | sev=4 | updated | m.okafor | access,mobile,password
T-04829 | 2027-03-08T11:29:44+09:00 | APAC | sev=1 | opened | p.wong | audit,backup,onboarding
T-08094 | 2027-03-07T22:55:07-04:00 | US-East | sev=2 | opened | w.grant | audit,password
T-08398 | 2027-03-08T01:57:23-04:00 | US-East | sev=1 | updated | d.carter | mobile,password
T-03327 | 2027-03-07T22:30:17-08:00 | US-West | sev=4 | opened | g.chan | email,printer
T-02178 | 2027-03-08T09:34:47+02:00 | EU-North | sev=4 | opened | l.berg | backup
T-08398 | 2027-03-08T05:00:23-04:00 | US-East | sev=3 | updated | w.grant | mobile,password
T-04804 | 2027-03-08T10:01:55+01:00 | EU-North | sev=1 | closed | a.nowak | backup,password
T-07144 | 2027-03-09T22:09:17+01:00 | EU-North | sev=2 | opened | m.jensen | email,password,vpn
T-02178 | 2027-03-08T13:54:47+02:00 | EU-North | sev=3 | updated | o.larsen | backup
T-09483 | 2027-03-08T21:30:27+09:00 | APAC | sev=3 | updated | k.tanaka | outage
T-08903 | 2027-03-08T13:30:44+01:00 | EU-West | sev=1 | closed | m.okafor | email,vpn
T-05646 | 2027-03-08T13:32:51+01:00 | EU-West | sev=2 | opened | m.okafor | network,password
T-04319 | 2027-03-08T09:30:38-04:00 | US-East | sev=1 | reopened | b.hughes | audit,licence
T-02955 | 2027-03-08T09:00:49-05:00 | US-East | sev=3 | opened | b.hughes | audit,legal-holds
T-06592 | 2027-03-08T06:46:23-08:00 | US-West | sev=4 | closed | r.young | outage,wifi
T-09437 | 2027-03-06T11:06:49-04:00 | US-East | sev=2 | updated | w.grant | access,network,printer
T-07051 | 2027-03-08T07:46:44-08:00 | US-West | sev=4 | closed | g.chan | printer
T-06488 | 2027-03-08T15:51:55+00:00 | EU-West | sev=4 | updated | p.silva | hardware,onboarding
T-03100 | 2027-03-09T01:05:33+08:00 | APAC | sev=1 | closed | s.iyer | outage
T-02465 | 2027-03-09T01:52:35+08:00 | APAC | sev=2 | updated | k.tanaka | access,password,printer
T-09483 | 2027-03-09T02:01:27+08:00 | APAC | sev=3 | updated | j.lee | outage
T-05240 | 2027-03-08T19:13:06+01:00 | EU-West | sev=4 | opened | m.okafor | outage,vpn
T-09483 | 2027-03-09T03:12:27+08:00 | APAC | sev=1 | updated | p.wong | outage
T-06252 | 2027-03-08T12:03:13-08:00 | US-West | sev=1 | updated | r.young | vpn,wifi
T-08494 | 2027-03-09T05:14:58+09:00 | APAC | sev=4 | opened | p.wong | licence,network
T-08094 | 2027-03-08T15:17:07-05:00 | US-East | sev=3 | updated | w.grant | audit,password
T-08398 | 2027-03-08T19:11:23-05:00 | US-East | sev=1 | updated | b.hughes | mobile,password
T-05605 | 2027-03-08T21:12:00-04:00 | US-East | sev=4 | opened | w.grant | audit,onboarding,vpn
T-02178 | 2027-03-09T02:42:47+01:00 | EU-North | sev=4 | updated | t.virtanen | backup
T-03100 | 2027-03-09T11:09:33+09:00 | APAC | sev=3 | reopened | k.tanaka | outage
T-02739 | 2027-03-09T03:30:17+01:00 | EU-North | sev=4 | opened | t.virtanen | onboarding
T-05322 | 2027-03-09T03:36:35+01:00 | EU-North | sev=2 | opened | l.berg | email,outage
T-02178 | 2027-03-09T06:32:47+02:00 | EU-North | sev=3 | updated | j.li | backup
T-06592 | 2027-03-09T09:16:23-07:00 | US-West | sev=3 | reopened | f.ortiz | outage,wifi
T-03711 | 2027-03-09T13:58:27+08:00 | APAC | sev=1 | opened | h.nguyen | access,password
T-05882 | 2027-03-09T15:00:31+08:00 | APAC | sev=2 | opened | d.kim | access,network
T-08763 | 2027-03-09T15:33:49+08:00 | APAC | sev=3 | opened | d.kim | network,printer
T-09433 | 2027-03-09T01:41:29-07:00 | US-West | sev=4 | opened | e.stone | onboarding,vpn
T-05125 | 2027-03-09T17:01:25+08:00 | APAC | sev=2 | opened | j.lee | network,printer,vpn
T-06792 | 2027-03-09T18:30:24+09:00 | APAC | sev=4 | opened | p.wong | audit
T-08094 | 2027-03-09T05:57:07-05:00 | US-East | sev=1 | updated | d.carter | audit,password
T-07144 | 2027-03-10T15:04:17+01:00 | EU-North | sev=1 | updated | e.holm | email,password,vpn
T-05005 | 2027-03-09T07:12:01-05:00 | US-East | sev=2 | opened | w.grant | backup,password
T-05322 | 2027-03-09T13:35:35+01:00 | EU-North | sev=2 | closed | e.holm | email,outage
T-04393 | 2027-03-09T05:39:09-08:00 | US-West | sev=1 | opened | f.ortiz | access,network
T-04829 | 2027-03-09T22:41:44+09:00 | APAC | sev=1 | closed | h.nguyen | audit,backup,onboarding
T-03530 | 2027-03-09T22:43:07+09:00 | APAC | sev=4 | opened | j.lee | hardware,vpn
T-08157 | 2027-03-09T10:43:43-04:00 | US-East | sev=3 | opened | k.brooks | outage,printer
T-06488 | 2027-03-07T17:50:55+01:00 | EU-West | sev=3 | opened | p.silva | hardware,onboarding
T-04592 | 2027-03-09T16:10:35+01:00 | EU-West | sev=2 | closed | m.okafor | legal-hold
T-06488 | 2027-03-09T16:41:55+00:00 | EU-West | sev=1 | updated | m.okafor | hardware,onboarding
T-08398 | 2027-03-09T13:15:23-04:00 | US-East | sev=1 | closed | b.hughes | mobile,password
T-08302 | 2027-03-10T02:15:27+09:00 | APAC | sev=4 | updated | r.sato | mobile,vpn
T-05804 | 2027-03-09T19:41:12+02:00 | EU-North | sev=4 | opened | o.larsen | outage,vpn
T-02465 | 2027-03-10T03:23:35+09:00 | APAC | sev=1 | updated | r.sato | access,password,printer
T-08789 | 2027-03-09T02:33:06+01:00 | EU-North | sev=1 | closed | m.jensen | hardware,password,vpn
T-09437 | 2027-03-09T13:49:49-05:00 | US-East | sev=1 | closed | b.hughes | access,network,printer
T-09035 | 2027-03-09T19:50:16+01:00 | EU-North | sev=2 | opened | a.nowak | email,outage
T-04480 | 2027-03-10T00:55:13+05:30 | APAC | sev=2 | opened | s.iyer | audit,licence,vpn
T-02178 | 2027-03-09T20:39:47+01:00 | EU-North | sev=3 | updated | t.virtanen | backup
T-05605 | 2027-03-09T14:41:00-05:00 | US-East | sev=3 | updated | d.carter | audit,onboarding,vpn
T-01323 | 2027-03-09T13:03:16-08:00 | US-West | sev=4 | opened | e.stone | network,onboarding,outage
T-06488 | 2027-03-09T23:30:55+01:00 | EU-West | sev=3 | closed | m.okafor | hardware,onboarding
T-08503 | 2027-03-10T08:30:03+09:00 | APAC | sev=4 | opened | p.wong | password,vpn
T-04480 | 2027-03-10T05:15:13+05:30 | APAC | sev=4 | updated | j.lee | audit,licence,vpn
T-05322 | 2027-03-10T02:08:35+02:00 | EU-North | sev=1 | reopened | l.berg | email,outage
T-02701 | 2027-03-10T01:19:13+01:00 | EU-West | sev=2 | opened | r.costa | onboarding
T-09391 | 2027-03-09T16:26:34-08:00 | US-West | sev=1 | updated | g.chan | licence,outage
T-05605 | 2027-03-09T20:36:00-05:00 | US-East | sev=4 | closed | d.carter | audit,onboarding,vpn
T-09035 | 2027-03-10T03:45:16+02:00 | EU-North | sev=2 | updated | e.holm | email,outage
T-09433 | 2027-03-09T19:18:29-07:00 | US-West | sev=2 | updated | t.riviera | onboarding,vpn
T-06353 | 2027-03-10T04:09:02+01:00 | EU-West | sev=4 | opened | c.dubois | outage,vpn
T-08763 | 2027-03-10T11:12:49+08:00 | APAC | sev=3 | updated | s.iyer | network,printer
T-08763 | 2027-03-10T13:43:49+05:30 | APAC | sev=2 | updated | s.iyer | network,printer
T-04520 | 2027-03-09T21:21:34-07:00 | US-West | sev=4 | opened | r.young | wifi
T-07677 | 2027-03-10T00:03:30-05:00 | US-East | sev=3 | opened | b.hughes | email
T-02178 | 2027-03-10T06:12:47+01:00 | EU-North | sev=1 | closed | j.li | backup
T-09437 | 2027-03-10T00:33:49-05:00 | US-East | sev=4 | reopened | t.rivera | access,network,printer
T-01323 | 2027-03-10T19:36:16-07:00 | US-West | sev=3 | closed | r.young | network,onboarding,outage
T-05466 | 2027-03-09T22:00:11-08:00 | US-West | sev=3 | opened | r.young | access,legal_hold
T-02206 | 2027-03-09T22:33:01-08:00 | US-West | sev=2 | opened | l.fisher | onboarding,wifi
T-04393 | 2027-03-10T00:01:09-07:00 | US-West | sev=3 | updated | e.stone | access,network
T-04520 | 2027-03-10T00:02:34-07:00 | US-West | sev=3 | updated | t.riviera | wifi
T-07144 | 2027-03-10T08:20:17+01:00 | EU-North | sev=3 | updated | t.virtanen | email,password,vpn
T-05882 | 2027-03-10T18:00:56+09:00 | APAC | sev=2 | closed | p.wong | access,network
T-03530 | 2027-03-10T18:07:07+09:00 | APAC | sev=4 | updated | k.tanaka | hardware,vpn
T-04480 | 2027-03-10T18:22:13+09:00 | APAC | sev=4 | updated | r.sato | audit,licence,vpn
T-09433 | 2027-03-10T01:41:29-08:00 | US-West | sev=3 | updated | l.fisher | onboarding,vpn
T-07833 | 2027-03-10T12:00:54+02:00 | EU-North | sev=3 | opened | l.berg | network,password,wifi
T-03530 | 2027-03-10T18:12:07+08:00 | APAC | sev=3 | updated | k.tanaka | hardware,vpn
T-02465 | 2027-03-10T18:30:35+08:00 | APAC | sev=3 | updated | d.kim | access,password,printer
T-04319 | 2027-03-10T06:43:38-04:00 | US-East | sev=2 | closed | b.hughes | audit,licence
T-09391 | 2027-03-09T15:23:34-08:00 | US-West | sev=3 | opened | t.riviera | licence,outage
T-09483 | 2027-03-10T20:28:27+09:00 | APAC | sev=4 | closed | j.lee | outage
T-08157 | 2027-03-10T07:03:43-05:00 | US-East | sev=4 | updated | k.brooks | outage,printer
T-01147 | 2027-03-10T14:15:00+01:00 | EU-West | sev=2 | closed | m.okafor | access,mobile,password
T-04520 | 2027-03-10T06:18:34-07:00 | US-West | sev=4 | updated | t.riviera | wifi
T-01320 | 2027-03-10T05:32:39-08:00 | US-West | sev=4 | opened | l.fisher | mobile,outage
T-08412 | 2027-03-10T14:35:12+01:00 | EU-North | sev=3 | opened | t.virtanen | access,mobile
T-01815 | 2027-03-10T15:13:05+01:00 | EU-North | sev=3 | opened | a.nowak | email,outage,printer
T-08302 | 2027-03-10T23:45:27+09:00 | APAC | sev=3 | updated | s.iyer | mobile,vpn
T-08494 | 2027-03-10T23:30:58+08:00 | APAC | sev=3 | closed | r.sato | licence,network
T-06252 | 2027-03-10T09:00:13-08:00 | US-West | sev=4 | closed | g.chan | vpn,wifi
T-02183 | 2027-03-10T17:26:57+00:00 | EU-West | sev=1 | opened | s.murphy | mobile
T-07833 | 2027-03-10T20:00:54+02:00 | EU-North | sev=3 | updated | e.holm | network,password,wifi
T-07144 | 2027-03-10T20:14:17+02:00 | EU-North | sev=2 | updated | l.berg | email,password,vpn
T-09391 | 2027-03-10T11:15:34-07:00 | US-West | sev=3 | updated | g.chen | licence,outage
T-07677 | 2027-03-10T15:34:30-05:00 | US-East | sev=3 | updated | w.grant | email
T-01323 | 2027-03-10T14:20:16-07:00 | US-West | sev=3 | updated | g.chen | network,onboarding,outage
T-04480 | 2027-03-11T05:34:13+08:00 | APAC | sev=2 | updated | s.iyer | audit,licence,vpn
T-06353 | 2027-03-10T23:44:02+01:00 | EU-West | sev=2 | updated | a.novak | outage,vpn
T-03054 | 2027-03-10T19:11:02-04:00 | US-East | sev=3 | opened | w.grant | audit,backup
T-02183 | 2027-03-10T23:20:57+00:00 | EU-West | sev=3 | updated | m.okafor | mobile
T-08503 | 2027-03-11T08:47:03+09:00 | APAC | sev=2 | updated | h.nguyen | password,vpn
T-06353 | 2027-03-11T00:51:02+00:00 | EU-West | sev=1 | updated | m.okafor | outage,vpn
T-04393 | 2027-03-10T22:21:09-07:00 | US-West | sev=2 | updated | t.riviera | access,network
T-05343 | 2027-03-11T09:38:15+01:00 | EU-North | sev=1 | opened | j.li | backup,onboarding
T-01815 | 2027-03-11T10:19:05+01:00 | EU-North | sev=2 | updated | j.li | email,outage,printer
T-05746 | 2027-03-11T10:41:26+00:00 | EU-West | sev=2 | opened | m.okafor | backup,licence
T-09023 | 2027-03-11T07:05:43-04:00 | US-East | sev=3 | opened | w.grant | email,network,printer
T-08094 | 2027-03-10T21:38:07-05:00 | US-East | sev=3 | closed | b.hughes | audit,password
T-04480 | 2027-03-11T17:40:13+05:30 | APAC | sev=4 | closed | j.lee | audit,licence,vpn
T-08094 | 2027-03-11T08:07:07-05:00 | US-East | sev=4 | reopened | t.rivera | audit,password
T-07677 | 2027-03-11T09:18:30-04:00 | US-East | sev=2 | updated | w.grant | email
T-08398 | 2027-03-11T08:51:23-05:00 | US-East | sev=1 | reopened | t.rivera | mobile,password
T-04520 | 2027-03-11T05:58:34-08:00 | US-West | sev=1 | updated | g.chan | wifi
T-02465 | 2027-03-11T23:06:35+09:00 | APAC | sev=4 | closed | p.wong | access,password,printer
T-08302 | 2027-03-13T14:12:27+08:00 | APAC | sev=3 | closed | s.iyer | mobile,vpn
T-07833 | 2027-03-11T18:27:54+01:00 | EU-North | sev=1 | updated | j.li | network,password,wifi
T-02178 | 2027-03-11T18:32:47+01:00 | EU-North | sev=3 | reopened | t.virtanen | backup
T-04237 | 2027-03-12T03:28:48+09:00 | APAC | sev=1 | opened | r.sato | backup,onboarding
T-08763 | 2027-03-12T03:17:49+08:00 | APAC | sev=3 | closed | s.iyer | network,printer
T-02955 | 2027-03-11T14:25:47-05:00 | US-East | sev=3 | closed | t.rivera | audit,legal-holds
T-08494 | 2027-03-12T07:21:58+09:00 | APAC | sev=2 | reopened | j.lee | licence,network
T-03044 | 2027-03-11T15:59:35-07:00 | US-West | sev=1 | opened | f.ortiz | network,printer
T-04393 | 2027-03-11T16:34:09-07:00 | US-West | sev=2 | closed | g.chen | access,network
T-03530 | 2027-03-12T05:49:07+05:30 | APAC | sev=3 | closed | s.iyer | hardware,vpn
T-07659 | 2027-03-12T09:41:00+09:00 | APAC | sev=4 | opened | d.kim | outage,password
T-07602 | 2027-03-12T01:01:39+00:00 | EU-West | sev=3 | opened | m.okafor | audit,backup,outage
T-05246 | 2027-03-12T02:07:34+01:00 | EU-North | sev=1 | opened | m.jensen | mobile,wifi
T-02003 | 2027-03-11T21:57:47-04:00 | US-East | sev=1 | opened | w.grant | access,hardware
T-04393 | 2027-03-11T18:29:09-08:00 | US-West | sev=2 | updated | r.young | access,network
T-05039 | 2027-03-12T14:27:55+09:00 | APAC | sev=3 | opened | d.kim | access,hardware
T-07867 | 2027-03-11T22:31:03-07:00 | US-West | sev=3 | opened | e.stone | access
T-05142 | 2027-03-12T07:00:00+01:00 | EU-West | sev=1 | opened | l.moreau | access,onboarding,outage
T-02761 | 2027-03-12T11:30:06+05:30 | APAC | sev=3 | opened | r.sato | email,printer
T-06298 | 2027-03-12T11:30:06+05:30 | APAC | sev=1 | opened | k.tanaka | password,wifi
T-02300 | 2027-03-12T08:00:12+02:00 | EU-North | sev=1 | opened | l.berg | hardware,licence,network
T-07609 | 2027-03-12T07:00:17+01:00 | EU-North | sev=3 | opened | l.berg | licence,vpn
T-03984 | 2027-03-11T23:00:18-07:00 | US-West | sev=1 | opened | e.stone | vpn
T-08987 | 2027-03-12T01:00:27-05:00 | US-East | sev=3 | opened | w.grant | licence,outage
T-01950 | 2027-03-12T02:00:53-04:00 | US-East | sev=1 | opened | m.okoye | audit,mobile,network
T-04520 | 2027-03-11T23:17:34-07:00 | US-West | sev=4 | closed | g.chen | wifi
T-06537 | 2027-03-12T16:00:11+09:00 | APAC | sev=1 | opened | p.wong | audit,email,outage
T-09275 | 2027-03-12T07:00:41+00:00 | EU-West | sev=1 | opened | m.okafor | audit
T-03044 | 2027-03-11T23:57:35-08:00 | US-West | sev=4 | updated | e.stone | network,printer
T-01272 | 2027-03-12T13:30:20+05:30 | APAC | sev=1 | opened | k.tanaka | vpn,wifi
T-02837 | 2027-03-12T03:00:32-05:00 | US-East | sev=1 | opened | w.grant | licence,outage,password
T-04603 | 2027-03-12T08:00:33+00:00 | EU-West | sev=1 | opened | c.dubois | outage,vpn
T-07144 | 2027-03-12T10:05:17+02:00 | EU-North | sev=4 | closed | m.jensen | email,password,vpn
T-06585 | 2027-03-12T09:17:15+01:00 | EU-North | sev=3 | opened | t.virtanen | audit,email
T-04863 | 2027-03-12T14:00:27+05:30 | APAC | sev=1 | opened | d.kim | audit,wifi
T-07057 | 2027-03-12T09:30:46+01:00 | EU-West | sev=1 | opened | m.okafor | hardware
T-04717 | 2027-03-12T14:30:18+05:30 | APAC | sev=1 | opened | p.wong | wifi
T-09351 | 2027-03-12T05:00:25-04:00 | US-East | sev=2 | opened | w.grant | mobile,network,outage
T-05882 | 2027-03-12T17:00:34+08:00 | APAC | sev=1 | reopened | s.iyer | access,network
T-01194 | 2027-03-12T09:00:45+00:00 | EU-West | sev=3 | opened | l.moreau | printer,wifi
T-05325 | 2027-03-12T04:00:50-05:00 | US-East | sev=2 | opened | t.rivera | vpn,wifi
T-02766 | 2027-03-12T10:00:54+01:00 | EU-North | sev=2 | opened | t.virtanen | email,mobile
T-03850 | 2027-03-12T18:43:20+09:00 | APAC | sev=1 | opened | r.sato | access,email
T-02692 | 2027-03-12T09:58:01+00:00 | EU-West | sev=4 | opened | s.murphy | hardware,network,vpn
T-02178 | 2027-03-12T11:01:47+01:00 | EU-North | sev=2 | closed | m.jensen | backup
T-04550 | 2027-03-12T02:31:44-08:00 | US-West | sev=3 | opened | e.stone | licence,printer
T-08412 | 2027-03-12T13:47:12+02:00 | EU-North | sev=1 | closed | e.holm | access,mobile
T-04119 | 2027-03-12T07:53:09-04:00 | US-East | sev=3 | opened | w.grant | audit,printer
T-04520 | 2027-03-12T04:25:34-08:00 | US-West | sev=2 | updated | e.stone | wifi
T-01584 | 2027-03-12T07:49:23-05:00 | US-East | sev=1 | opened | w.grant | hardware,wifi
T-07144 | 2027-03-12T14:16:17+01:00 | EU-North | sev=2 | reopened | t.virtanen | email,password,vpn
T-01749 | 2027-03-13T01:14:18+09:00 | APAC | sev=1 | opened | j.lee | access,onboarding
T-06585 | 2027-03-12T18:57:15+02:00 | EU-North | sev=4 | updated | t.virtanen | audit,email
T-03561 | 2027-03-12T13:07:42-04:00 | US-East | sev=3 | opened | b.hughes | backup,network,printer
T-07833 | 2027-03-12T18:16:54+01:00 | EU-North | sev=2 | updated | m.jensen | network,password,wifi
T-03850 | 2027-03-12T23:56:20+05:30 | APAC | sev=3 | updated | k.tanaka | access,email
T-07677 | 2027-03-12T14:29:30-04:00 | US-East | sev=4 | closed | m.okoye | email
T-08503 | 2027-03-13T03:35:03+09:00 | APAC | sev=2 | closed | k.tanaka | password,vpn
T-09035 | 2027-03-12T19:48:16+01:00 | EU-North | sev=1 | closed | e.holm | email,outage
T-09433 | 2027-03-12T11:12:29-08:00 | US-West | sev=2 | closed | r.young | onboarding,vpn
T-06353 | 2027-03-12T20:30:02+00:00 | EU-West | sev=1 | closed | m.okafor | outage,vpn
T-01584 | 2027-03-12T16:46:23-05:00 | US-East | sev=2 | closed | k.brooks | hardware,wifi
T-04550 | 2027-03-12T13:57:44-08:00 | US-West | sev=1 | updated | g.chen | licence,printer
T-05466 | 2027-03-12T14:10:06-08:00 | US-West | sev=2 | closed | g.chan | access,legal_hold
T-02003 | 2027-03-12T17:40:47-05:00 | US-East | sev=3 | updated | b.hughes | access,hardware
T-03044 | 2027-03-12T14:58:35-08:00 | US-West | sev=2 | updated | g.chen | network,printer
T-01668 | 2027-03-13T03:05:52+00:00 | EU-West | sev=2 | opened | m.okafor | access,audit,network
T-06357 | 2027-03-12T22:15:12-05:00 | US-East | sev=1 | opened | t.rivera | onboarding,outage
T-07677 | 2027-03-12T22:22:30-05:00 | US-East | sev=1 | reopened | w.grant | email
T-02183 | 2027-03-13T03:27:57+00:00 | EU-West | sev=2 | closed | l.moreau | mobile
T-07833 | 2027-03-13T04:34:54+01:00 | EU-North | sev=4 | updated | t.virtanen | network,password,wifi
T-03044 | 2027-03-12T20:44:35-07:00 | US-West | sev=4 | closed | e.stone | network,printer
T-02825 | 2027-03-13T12:45:16+08:00 | APAC | sev=1 | opened | p.wong | outage,vpn
T-08918 | 2027-03-13T14:10:23+09:00 | APAC | sev=2 | opened | p.wong | hardware
T-04119 | 2027-03-13T19:27:09-05:00 | US-East | sev=3 | updated | t.rivera | audit,printer
T-04853 | 2027-03-13T02:00:34-04:00 | US-East | sev=1 | opened | k.brooks | backup,licence
T-02040 | 2027-03-13T07:00:35+01:00 | EU-North | sev=1 | opened | a.nowak | outage
T-04183 | 2027-03-13T06:00:40+00:00 | EU-West | sev=2 | opened | l.moreau | onboarding,outage
T-02413 | 2027-03-12T23:00:48-07:00 | US-West | sev=2 | opened | r.young | email,mobile
T-05160 | 2027-03-13T14:00:48+08:00 | APAC | sev=1 | opened | r.sato | outage
T-03391 | 2027-03-13T12:00:07+05:30 | APAC | sev=1 | opened | j.lee | mobile,network
T-07435 | 2027-03-13T07:30:10+01:00 | EU-West | sev=1 | opened | l.moreau | hardware,licence
T-04107 | 2027-03-12T23:30:21-07:00 | US-West | sev=1 | opened | f.ortiz | access,hardware,network
T-04050 | 2027-03-13T02:30:31-04:00 | US-East | sev=1 | opened | d.carter | audit,backup,onboarding
T-09407 | 2027-03-13T07:30:36+01:00 | EU-North | sev=1 | opened | e.holm | access,audit,onboarding
T-02603 | 2027-03-13T14:30:38+08:00 | APAC | sev=1 | opened | s.iyer | access,mobile,onboarding
T-01000 | 2027-03-13T09:00:01+02:00 | EU-North | sev=1 | opened | o.larsen | vpn
T-06319 | 2027-03-13T03:00:02-04:00 | US-East | sev=1 | opened | w.grant | backup,onboarding,password
T-05395 | 2027-03-13T08:00:04+01:00 | EU-North | sev=1 | opened | o.larsen | access,printer,vpn
T-07617 | 2027-03-13T07:00:11+00:00 | EU-West | sev=1 | opened | p.silva | wifi
T-09596 | 2027-03-13T02:00:12-05:00 | US-East | sev=2 | opened | w.grant | email,outage
T-02438 | 2027-03-13T09:00:24+02:00 | EU-North | sev=1 | opened | t.virtanen | audit
T-09785 | 2027-03-13T16:00:31+09:00 | APAC | sev=1 | opened | k.tanaka | access,onboarding
T-06924 | 2027-03-13T08:00:53+01:00 | EU-West | sev=1 | opened | p.silva | network,password
T-01723 | 2027-03-13T00:00:56-07:00 | US-West | sev=1 | opened | e.stone | email,network
T-07019 | 2027-03-13T08:00:56+01:00 | EU-North | sev=1 | opened | o.larsen | access,licence,vpn
T-02692 | 2027-03-13T07:14:01+00:00 | EU-West | sev=4 | updated | p.silva | hardware,network,vpn
T-07781 | 2027-03-13T09:45:18+01:00 | EU-West | sev=3 | opened | p.silva | licence
T-05039 | 2027-03-13T14:30:06+05:30 | APAC | sev=1 | updated | p.wong | access,hardware
T-02701 | 2027-03-13T09:00:18+00:00 | EU-West | sev=1 | updated | c.dubois | onboarding
T-03327 | 2027-03-13T02:00:54-07:00 | US-West | sev=1 | updated | f.ortiz | email,printer
T-03330 | 2027-03-13T02:32:04-07:00 | US-West | sev=1 | opened | f.ortiz | audit,network
T-07659 | 2027-03-13T20:48:00+09:00 | APAC | sev=1 | closed | k.tanaka | outage,password
T-04119 | 2027-03-13T07:57:09-04:00 | US-East | sev=1 | updated | t.rivera | audit,printer
T-07057 | 2027-03-13T13:00:06+01:00 | EU-West | sev=2 | updated | c.dubois | hardware
T-04863 | 2027-03-13T17:30:39+05:30 | APAC | sev=3 | updated | s.iyer | audit,wifi
T-09391 | 2027-03-13T01:39:34-07:00 | US-West | sev=3 | closed | g.chen | licence,outage
T-01668 | 2027-03-13T15:16:52+01:00 | EU-West | sev=4 | updated | m.okafor | access,audit,network
T-03330 | 2027-03-13T06:46:04-08:00 | US-West | sev=4 | updated | r.young | audit,network
T-08826 | 2027-03-13T20:43:57+05:30 | APAC | sev=2 | opened | r.sato | backup,onboarding
T-04216 | 2027-03-13T16:58:08+01:00 | EU-West | sev=1 | opened | s.murphy | email,licence
T-08494 | 2027-03-13T21:52:58+05:30 | APAC | sev=1 | closed | s.iyer | licence,network
T-06585 | 2027-03-13T18:23:15+02:00 | EU-North | sev=4 | updated | t.virtanen | audit,email
T-06357 | 2027-03-13T11:34:12-05:00 | US-East | sev=4 | updated | b.hughes | onboarding,outage
T-06985 | 2027-03-13T18:45:47+01:00 | EU-West | sev=4 | opened | l.moreau | licence,printer
T-02692 | 2027-03-13T20:52:01+01:00 | EU-West | sev=2 | updated | m.okafor | hardware,network,vpn
T-03782 | 2027-03-13T12:00:59-08:00 | US-West | sev=2 | opened | g.chan | audit,email,password
T-03850 | 2027-03-14T01:46:20+05:30 | APAC | sev=2 | closed | h.nguyen | access,email
T-05265 | 2027-03-13T20:44:32+00:00 | EU-West | sev=2 | opened | m.okafor | printer,wifi
T-04654 | 2027-03-15T20:54:04+08:00 | APAC | sev=2 | updated | j.lee | access,password
T-02003 | 2027-03-13T17:29:47-04:00 | US-East | sev=1 | updated | k.brooks | access,hardware
T-08157 | 2027-03-12T20:41:43-05:00 | US-East | sev=3 | closed | b.hughes | outage,printer
T-08398 | 2027-03-13T18:09:23-04:00 | US-East | sev=2 | closed | t.rivera | mobile,password
T-07781 | 2027-03-13T23:32:18+01:00 | EU-West | sev=3 | updated | p.silva | licence
T-03330 | 2027-03-13T15:42:04-07:00 | US-West | sev=1 | updated | e.stone | audit,network
T-07144 | 2027-03-14T00:19:17+01:00 | EU-North | sev=4 | closed | t.virtanen | email,password,vpn
T-01272 | 2027-03-13T23:20:17+00:00 | APAC | sev=1 | closed | j.lee | vpn,wifi
T-04603 | 2027-03-13T23:50:08+00:00 | EU-West | sev=1 | closed | l.moreau | outage,vpn
T-05125 | 2027-03-14T08:59:59+09:00 | APAC | sev=1 | closed | j.lee | network,printer,vpn
T-05246 | 2027-03-14T00:59:59+01:00 | EU-North | sev=1 | closed | t.virtanen | mobile,wifi
T-06792 | 2027-03-14T05:29:59+05:30 | APAC | sev=1 | closed | s.iyer | audit
T-07602 | 2027-03-14T00:00:00+00:00 | EU-West | sev=1 | closed | m.okafor | audit,backup,outage
T-09023 | 2027-03-13T19:00:00-05:00 | US-East | sev=1 | closed | m.okoye | email,network,printer
T-04079 | 2027-03-13T19:32:29-05:00 | US-East | sev=2 | opened | n.patel | mobile
T-02414 | 2027-03-14T08:44:59+08:00 | APAC | sev=2 | opened | h.nguyen | email,hardware
T-08826 | 2027-03-14T09:36:57+08:00 | APAC | sev=1 | updated | d.kim | backup,onboarding
T-03711 | 2027-03-14T12:05:00+09:00 | APAC | sev=1 | closed | p.wong | access,password
T-08603 | 2027-03-13T20:30:57-07:00 | US-West | sev=1 | opened | f.ortiz | hardware,wifi
T-06537 | 2027-03-14T09:30:00+05:30 | APAC | sev=1 | closed | j.lee | audit,email,outage
T-06357 | 2027-03-14T00:17:12-04:00 | US-East | sev=1 | updated | m.okoye | onboarding,outage
T-09275 | 2027-03-14T05:00:00+00:00 | EU-West | sev=2 | closed | p.silva | audit
T-04216 | 2027-03-14T06:27:08+01:00 | EU-West | sev=2 | updated | c.dubois | email,licence
T-04654 | 2027-03-14T13:48:04+08:00 | APAC | sev=2 | opened | r.sato | access,password
T-05804 | 2027-03-14T08:15:00+02:00 | EU-North | sev=1 | closed | m.jensen | outage,vpn
T-02040 | 2027-03-14T09:00:00+02:00 | EU-North | sev=1 | closed | j.li | outage
T-04853 | 2027-03-14T02:00:00-05:00 | US-East | sev=1 | closed | b.hughes | backup,licence
T-05160 | 2027-03-14T12:30:00+05:30 | APAC | sev=1 | closed | s.iyer | outage
T-06537 | 2027-03-14T19:30:00+05:30 | APAC | sev=1 | closed | s.iyer | audit,email,outage
T-09275 | 2027-03-14T15:00:00+01:00 | EU-West | sev=1 | closed | l.moreau | audit
T-04216 | 2027-03-14T08:16:08+01:00 | EU-West | sev=4 | updated | m.okafor | email,licence
T-03391 | 2027-03-14T07:26:32+00:00 | APAC | sev=1 | closed | j.lee | mobile,network
T-02413 | 2027-03-13T23:30:00-08:00 | US-West | sev=3 | closed | r.young | email,mobile
T-04183 | 2027-03-14T08:30:00+01:00 | EU-West | sev=3 | closed | l.moreau | onboarding,outage
T-09437 | 2027-03-12T03:32:49-05:00 | US-East | sev=4 | closed | m.okoye | access,network,printer
T-06537 | 2027-03-14T17:00:00+09:00 | APAC | sev=1 | reopened | p.wong | audit,email,outage
T-09275 | 2027-03-14T08:00:00+00:00 | EU-West | sev=1 | reopened | m.okafor | audit
T-03984 | 2027-03-14T01:10:00-07:00 | US-West | sev=1 | closed | g.chen | vpn
T-05142 | 2027-03-14T08:10:00+00:00 | EU-West | sev=1 | closed | p.silva | access,onboarding,outage
T-04079 | 2027-03-14T04:10:29-04:00 | US-East | sev=4 | updated | t.rivera | mobile
T-04081 | 2027-03-14T03:13:08-05:00 | US-East | sev=3 | opened | w.grant | backup
T-02040 | 2027-03-14T10:00:00+01:00 | EU-North | sev=1 | reopened | t.virtanen | outage
T-04853 | 2027-03-14T04:00:00-05:00 | US-East | sev=1 | reopened | n.patel | backup,licence
T-05160 | 2027-03-14T14:30:00+05:30 | APAC | sev=1 | reopened | h.nguyen | outage
T-07867 | 2027-03-14T02:00:00-07:00 | US-West | sev=1 | closed | g.chen | access
T-02830 | 2027-03-14T14:30:51+05:30 | APAC | sev=1 | opened | r.sato | outage,password
T-02519 | 2027-03-14T05:00:56-04:00 | US-East | sev=1 | opened | k.brooks | email,password
T-01000 | 2027-03-14T10:10:57+01:00 | EU-North | sev=1 | closed | m.jensen | vpn
T-09407 | 2027-03-14T09:19:21+00:00 | EU-North | sev=1 | closed | m.jensen | access,audit,onboarding
T-02413 | 2027-03-14T02:00:00-08:00 | US-West | sev=2 | reopened | f.ortiz | email,mobile
T-04183 | 2027-03-14T10:00:00+00:00 | EU-West | sev=2 | reopened | a.novak | onboarding,outage
T-07617 | 2027-03-14T10:15:02+00:00 | EU-West | sev=1 | closed | p.silva | wifi
T-01749 | 2027-03-14T19:18:00+09:00 | APAC | sev=1 | closed | s.iyer | access,onboarding
T-01950 | 2027-03-14T05:20:00-05:00 | US-East | sev=1 | closed | m.okoye | audit,mobile,network
T-02300 | 2027-03-14T12:20:00+02:00 | EU-North | sev=1 | closed | j.li | hardware,licence,network
T-06298 | 2027-03-14T15:50:00+05:30 | APAC | sev=1 | closed | p.wong | password,wifi
T-02106 | 2027-03-14T02:30:24-08:00 | US-West | sev=1 | closed | g.chen | access,wifi
T-06985 | 2027-03-14T10:39:47+00:00 | EU-West | sev=1 | updated | m.okafor | licence,printer
T-07019 | 2027-03-14T12:11:16+01:00 | EU-North | sev=2 | closed | m.jensen | access,licence,vpn
T-05343 | 2027-03-14T12:11:52+01:00 | EU-North | sev=1 | closed | m.jensen | backup,onboarding
T-01000 | 2027-03-14T13:20:06+02:00 | EU-North | sev=1 | reopened | m.jensen | vpn
T-05325 | 2027-03-14T06:25:08-05:00 | US-East | sev=1 | closed | m.okoye | vpn,wifi
T-02766 | 2027-03-14T12:25:19+01:00 | EU-North | sev=1 | closed | m.jensen | email,mobile
T-02761 | 2027-03-14T19:40:00+08:00 | APAC | sev=3 | closed | s.iyer | email,printer
T-07609 | 2027-03-14T13:40:00+02:00 | EU-North | sev=3 | closed | j.li | licence,vpn
T-08987 | 2027-03-14T07:40:00-04:00 | US-East | sev=3 | closed | b.hughes | licence,outage
T-07435 | 2027-03-14T11:52:32+00:00 | EU-West | sev=1 | closed | p.silva | hardware,licence
T-05240 | 2027-03-14T12:00:00+00:00 | EU-West | sev=1 | closed | p.silva | outage,vpn
T-02438 | 2027-03-14T13:00:31+01:00 | EU-North | sev=1 | reopened | j.li | audit
T-05395 | 2027-03-14T13:07:53+01:00 | EU-North | sev=3 | closed | m.jensen | access,printer,vpn
T-01723 | 2027-03-14T04:32:33-08:00 | US-West | sev=3 | closed | r.young | email,network
T-04863 | 2027-03-14T21:40:03+09:00 | APAC | sev=3 | closed | p.wong | audit,wifi
T-07057 | 2027-03-14T12:40:51+00:00 | EU-West | sev=2 | closed | l.moreau | hardware
T-06319 | 2027-03-14T07:41:33-05:00 | US-East | sev=3 | closed | m.okoye | backup,onboarding,password
T-02603 | 2027-03-14T12:54:08+00:00 | APAC | sev=1 | closed | s.iyer | access,mobile,onboarding
T-05882 | 2027-03-14T22:00:35+09:00 | APAC | sev=1 | closed | s.iyer | access,network
T-02519 | 2027-03-14T08:00:47-05:00 | US-East | sev=1 | updated | m.okoye | email,password
T-02830 | 2027-03-14T22:00:47+09:00 | APAC | sev=1 | updated | k.tanaka | outage,password
T-05542 | 2027-03-14T08:05:00-05:00 | US-East | sev=1 | closed | b.hughes | vpn
T-01194 | 2027-03-14T14:10:22+01:00 | EU-West | sev=1 | closed | l.moreau | printer,wifi
T-04717 | 2027-03-14T18:44:34+05:30 | APAC | sev=1 | closed | s.iyer | wifi
T-03561 | 2027-03-14T08:24:48-05:00 | US-East | sev=1 | closed | m.okoye | backup,network,printer
T-09351 | 2027-03-14T08:35:47-05:00 | US-East | sev=1 | closed | t.rivera | mobile,network,outage
T-02692 | 2027-03-14T14:55:01+01:00 | EU-West | sev=4 | updated | p.silva | hardware,network,vpn
T-05265 | 2027-03-14T14:58:32+01:00 | EU-West | sev=2 | updated | r.costa | printer,wifi
T-06924 | 2027-03-14T14:59:37+01:00 | EU-West | sev=4 | closed | p.silva | network,password
T-09596 | 2027-03-14T09:00:07-05:00 | US-East | sev=1 | closed | b.hughes | email,outage
T-09785 | 2027-03-14T23:12:00+09:00 | APAC | sev=2 | closed | s.iyer | access,onboarding
T-05746 | 2027-03-14T15:16:34+01:00 | EU-West | sev=1 | closed | m.okafor | backup,licence
T-02761 | 2027-03-15T00:00:00+09:00 | APAC | sev=1 | updated | p.wong | email,printer
T-07609 | 2027-03-14T16:00:00+01:00 | EU-North | sev=1 | updated | m.jensen | licence,vpn
T-08987 | 2027-03-14T11:00:00-04:00 | US-East | sev=1 | updated | n.patel | licence,outage
T-01000 | 2027-03-14T16:30:02+01:00 | EU-North | sev=2 | closed | m.jensen | vpn
T-03188 | 2027-03-14T07:40:25-08:00 | US-West | sev=1 | opened | g.chan | network,onboarding,wifi
T-04050 | 2027-03-14T15:53:19+00:00 | US-East | sev=1 | closed | t.rivera | audit,backup,onboarding
T-02438 | 2027-03-14T18:00:02+02:00 | EU-North | sev=1 | closed | t.virtanen | audit
T-09596 | 2027-03-14T12:00:58-04:00 | US-East | sev=1 | reopened | d.carter | email,outage
T-05542 | 2027-03-12T02:00:17-05:00 | US-East | sev=1 | opened | n.patel | vpn
T-05039 | 2027-03-15T00:19:05+08:00 | APAC | sev=4 | closed | p.wong | access,hardware
T-05682 | 2027-03-15T22:23:04-07:00 | US-West | sev=2 | opened | l.fisher | access,audit
T-02106 | 2027-03-12T00:00:28-07:00 | US-West | sev=1 | opened | l.fisher | access,wifi
T-02040 | 2027-03-14T18:00:00+01:00 | EU-North | sev=3 | closed | j.li | outage
T-04853 | 2027-03-14T13:00:00-04:00 | US-East | sev=3 | closed | b.hughes | backup,licence
T-05160 | 2027-03-15T02:00:00+09:00 | APAC | sev=3 | closed | p.wong | outage
T-07490 | 2027-03-14T18:10:27+01:00 | EU-West | sev=1 | opened | s.murphy | backup,licence,password
T-02438 | 2027-03-14T09:00:54+01:00 | EU-North | sev=2 | closed | m.jensen | audit
T-03327 | 2027-03-14T10:27:05-08:00 | US-West | sev=2 | closed | g.chen | email,printer
T-05005 | 2027-03-14T13:30:00-05:00 | US-East | sev=1 | closed | t.rivera | backup,password
T-02825 | 2027-03-15T02:30:43+08:00 | APAC | sev=1 | closed | p.wong | outage,vpn
T-04107 | 2027-03-14T18:39:51+00:00 | US-West | sev=1 | closed | g.chen | access,hardware,network
T-02413 | 2027-03-14T11:00:00-08:00 | US-West | sev=1 | closed | r.young | email,mobile
T-04183 | 2027-03-14T19:00:00+00:00 | EU-West | sev=1 | closed | l.moreau | onboarding,outage
T-02701 | 2027-03-14T19:09:05+00:00 | EU-West | sev=3 | closed | l.moreau | onboarding
T-08918 | 2027-03-15T04:10:10+09:00 | APAC | sev=1 | closed | s.iyer | hardware
T-09596 | 2027-03-14T15:00:20-05:00 | US-East | sev=1 | closed | b.hughes | email,outage
T-03984 | 2027-03-14T13:10:00-08:00 | US-West | sev=1 | reopened | f.ortiz | vpn
T-05142 | 2027-03-14T22:10:00+01:00 | EU-West | sev=1 | reopened | c.dubois | access,onboarding,outage
T-06985 | 2027-03-14T22:13:47+01:00 | EU-West | sev=4 | updated | l.moreau | licence,printer
T-04654 | 2027-03-15T03:05:04+05:30 | APAC | sev=1 | updated | h.nguyen | access,password
T-04216 | 2027-03-15T00:59:08+01:00 | EU-West | sev=4 | updated | s.murphy | email,licence
T-01320 | 2027-03-14T15:59:59-08:00 | US-West | sev=1 | closed | g.chen | mobile,outage
T-02739 | 2027-03-15T01:59:59+02:00 | EU-North | sev=1 | closed | m.jensen | onboarding
T-04237 | 2027-03-15T08:59:59+09:00 | APAC | sev=1 | closed | j.lee | backup,onboarding
T-02206 | 2027-03-14T16:00:00-08:00 | US-West | sev=1 | closed | g.chan | onboarding,wifi
T-03054 | 2027-03-14T20:00:00-04:00 | US-East | sev=1 | closed | t.rivera | audit,backup
T-05646 | 2027-03-15T01:00:00+01:00 | EU-West | sev=1 | closed | p.silva | network,password
T-02837 | 2027-03-15T00:10:30+00:00 | US-East | sev=1 | closed | m.okoye | licence,outage,password
T-04654 | 2027-03-15T08:39:04+08:00 | APAC | sev=1 | updated | h.nguyen | access,password
T-01950 | 2027-03-14T21:00:00-04:00 | US-East | sev=1 | reopened | k.brooks | audit,mobile,network
T-04717 | 2027-03-15T10:10:14+09:00 | APAC | sev=1 | updated | p.wong | wifi
T-04550 | 2027-03-14T17:49:44-08:00 | US-West | sev=3 | closed | t.riviera | licence,printer
T-01668 | 2027-03-15T02:31:52+00:00 | EU-West | sev=1 | closed | p.silva | access,audit,network
T-06443 | 2027-03-17T00:48:38+08:00 | APAC | sev=3 | opened | s.iyer | hardware
T-03782 | 2027-03-14T19:20:16-08:00 | US-West | sev=1 | closed | g.chen | audit,email,password
T-01038 | 2027-03-15T08:59:26+05:30 | APAC | sev=4 | opened | j.lee | mobile,vpn
T-02300 | 2027-03-15T06:00:00+02:00 | EU-North | sev=1 | reopened | e.holm | hardware,licence,network
T-09581 | 2027-03-15T05:08:53+01:00 | EU-North | sev=3 | opened | e.holm | outage,wifi
T-07677 | 2027-03-15T00:17:30-04:00 | US-East | sev=2 | closed | m.okoye | email
T-01668 | 2027-03-15T04:37:52+00:00 | EU-West | sev=1 | reopened | c.dubois | access,audit,network
T-08603 | 2027-03-14T22:05:42-07:00 | US-West | sev=1 | closed | g.chan | hardware,wifi
T-01950 | 2027-03-15T02:00:00-04:00 | US-East | sev=1 | closed | m.okoye | audit,mobile,network
T-02692 | 2027-03-15T08:09:01+01:00 | EU-West | sev=3 | closed | m.okafor | hardware,network,vpn
T-01194 | 2027-03-15T08:55:36+01:00 | EU-West | sev=3 | updated | p.silva | printer,wifi
T-07617 | 2027-03-15T09:00:30+01:00 | EU-West | sev=1 | reopened | c.dubois | wifi
T-04081 | 2027-03-15T03:09:08-05:00 | US-East | sev=4 | closed | n.patel | backup
T-09351 | 2027-03-15T03:33:03-05:00 | US-East | sev=2 | updated | k.brooks | mobile,network,outage
T-02300 | 2027-03-15T11:00:00+02:00 | EU-North | sev=1 | closed | m.jensen | hardware,licence,network
T-02766 | 2027-03-15T11:15:22+02:00 | EU-North | sev=2 | reopened | t.virtanen | email,mobile
T-02692 | 2027-03-15T10:08:01+00:00 | EU-West | sev=2 | updated | c.dubois | hardware,network,vpn
T-07545 | 2027-03-15T04:46:33-07:00 | US-West | sev=3 | opened | g.chen | password
T-07781 | 2027-03-15T12:57:18+01:00 | EU-West | sev=2 | closed | p.silva | licence
T-04240 | 2027-03-15T06:32:13-07:00 | US-West | sev=2 | opened | g.chen | audit
T-08826 | 2027-03-15T19:25:57+05:30 | APAC | sev=1 | closed | d.kim | backup,onboarding
T-07490 | 2027-03-15T14:59:27+01:00 | EU-West | sev=1 | closed | s.murphy | backup,licence,password
T-07833 | 2027-03-15T16:01:54+02:00 | EU-North | sev=2 | closed | j.li | network,password,wifi
T-08526 | 2027-03-15T23:12:57+09:00 | APAC | sev=4 | opened | k.tanaka | password
T-09581 | 2027-03-15T16:36:53+02:00 | EU-North | sev=3 | closed | o.larsen | outage,wifi
T-04081 | 2027-03-15T12:25:08-05:00 | US-East | sev=4 | reopened | t.rivera | backup
T-04654 | 2027-03-15T13:58:04+05:30 | APAC | sev=3 | closed | p.wong | access,password
T-07833 | 2027-03-15T20:39:54+02:00 | EU-North | sev=4 | updated | o.larsen | network,password,wifi
T-08868 | 2027-03-15T19:57:29+01:00 | EU-North | sev=1 | opened | e.holm | licence,mobile
T-02414 | 2027-03-16T04:09:59+09:00 | APAC | sev=4 | closed | r.sato | email,hardware
T-04216 | 2027-03-15T19:19:08+00:00 | EU-West | sev=3 | updated | p.silva | email,licence
T-02495 | 2027-03-16T19:09:46-07:00 | US-West | sev=2 | opened | g.chen | network,vpn
T-08868 | 2027-03-15T22:10:29+02:00 | EU-North | sev=2 | updated | l.berg | licence,mobile
T-03330 | 2027-03-15T16:47:04-07:00 | US-West | sev=3 | closed | f.ortiz | audit,network
T-06298 | 2027-03-16T11:00:00+09:00 | APAC | sev=1 | reopened | r.sato | password,wifi
T-06985 | 2027-03-16T03:48:47+01:00 | EU-West | sev=4 | closed | c.dubois | licence,printer
T-02003 | 2027-03-15T22:59:47-04:00 | US-East | sev=4 | closed | m.okoye | access,hardware
T-02391 | 2027-03-15T22:32:50-05:00 | US-East | sev=2 | opened | b.hughes | email,licence,printer
T-08526 | 2027-03-16T13:16:57+08:00 | APAC | sev=3 | updated | h.nguyen | password
T-03630 | 2027-03-16T13:38:29+08:00 | APAC | sev=4 | opened | p.wong | email,onboarding
T-06298 | 2027-03-16T12:30:00+05:30 | APAC | sev=1 | closed | j.lee | password,wifi
T-06046 | 2027-03-16T08:16:07+01:00 | EU-North | sev=3 | opened | t.virtanen | backup,mobile,outage
T-06585 | 2027-03-16T09:48:15+02:00 | EU-North | sev=1 | closed | t.virtanen | audit,email
T-08274 | 2027-03-16T09:01:34+01:00 | EU-North | sev=4 | opened | e.holm | password
T-03918 | 2027-03-16T03:44:46-05:00 | US-East | sev=1 | opened | n.patel | backup,hardware
T-06585 | 2027-03-16T11:09:15+02:00 | EU-North | sev=1 | updated | l.berg | audit,email
T-05325 | 2027-03-16T04:15:15-05:00 | US-East | sev=2 | reopened | n.patel | vpn,wifi
T-03918 | 2027-03-16T06:02:46-04:00 | US-East | sev=2 | updated | m.okoye | backup,hardware
T-07545 | 2027-03-16T02:38:33-08:00 | US-West | sev=4 | updated | f.ortiz | password
T-05265 | 2027-03-16T11:48:32+01:00 | EU-West | sev=1 | closed | c.dubois | printer,wifi
T-04119 | 2027-03-16T06:59:09-05:00 | US-East | sev=3 | closed | t.rivera | audit,printer
T-02003 | 2027-03-16T09:26:47-04:00 | US-East | sev=2 | reopened | m.okoye | access,hardware
T-02391 | 2027-03-16T10:03:50-04:00 | US-East | sev=4 | updated | m.okoye | email,licence,printer
T-08868 | 2027-03-16T15:46:29+01:00 | EU-North | sev=4 | updated | a.nowak | licence,mobile
T-04119 | 2027-03-16T10:23:09-05:00 | US-East | sev=2 | updated | m.okoye | audit,printer
T-03188 | 2027-03-16T10:06:25-07:00 | US-West | sev=4 | closed | l.fisher | network,onboarding,wifi
T-07850 | 2027-03-16T18:54:55+01:00 | EU-North | sev=2 | closed | o.larsen | password,wifi
T-05682 | 2027-03-16T13:58:04-07:00 | US-West | sev=4 | updated | e.stone | access,audit
T-04079 | 2027-03-16T18:18:29-04:00 | US-East | sev=2 | closed | w.grant | mobile
T-07850 | 2027-03-16T11:38:55+01:00 | EU-North | sev=2 | opened | m.jensen | password,wifi
T-07781 | 2027-03-17T02:29:18+01:00 | EU-West | sev=1 | reopened | c.dubois | licence
T-01038 | 2027-03-17T07:53:26+05:30 | APAC | sev=4 | closed | k.tanaka | mobile,vpn
T-08274 | 2027-03-17T04:49:34+02:00 | EU-North | sev=4 | updated | t.virtanen | password
T-04461 | 2027-03-17T09:02:48+05:30 | APAC | sev=1 | opened | s.iyer | mobile,onboarding
T-02391 | 2027-03-17T00:05:50-04:00 | US-East | sev=4 | updated | t.rivera | email,licence,printer
T-08868 | 2027-03-17T08:54:29+02:00 | EU-North | sev=4 | updated | j.li | licence,mobile
T-02763 | 2027-03-17T09:04:39+02:00 | EU-North | sev=2 | opened | j.li | hardware
T-02495 | 2027-03-16T23:41:46-08:00 | US-West | sev=3 | updated | r.young | network,vpn
T-02039 | 2027-03-17T16:51:27+09:00 | APAC | sev=1 | opened | j.lee | access,audit,hardware
T-01668 | 2027-03-17T08:35:52+00:00 | EU-West | sev=2 | closed | m.okafor | access,audit,network
T-04778 | 2027-03-17T09:51:21+01:00 | EU-West | sev=2 | opened | r.costa | mobile,outage,wifi
T-07617 | 2027-03-17T10:00:09+01:00 | EU-West | sev=1 | closed | m.okafor | wifi
T-07914 | 2027-03-17T19:04:02-08:00 | US-West | sev=2 | updated | r.young | vpn
T-02495 | 2027-03-17T02:04:46-08:00 | US-West | sev=1 | closed | r.young | network,vpn
T-07914 | 2027-03-17T02:46:02-08:00 | US-West | sev=1 | opened | e.stone | vpn
T-04778 | 2027-03-17T12:21:21+01:00 | EU-West | sev=4 | updated | c.dubois | mobile,outage,wifi
T-05682 | 2027-03-17T05:30:04-07:00 | US-West | sev=3 | updated | e.stone | access,audit
T-08274 | 2027-03-17T14:43:34+02:00 | EU-North | sev=2 | closed | a.nowak | password
T-06443 | 2027-03-17T22:17:38+08:00 | APAC | sev=4 | updated | h.nguyen | hardware
T-04461 | 2027-03-17T20:01:48+05:30 | APAC | sev=1 | updated | h.nguyen | mobile,onboarding
T-04240 | 2027-03-17T12:28:13-08:00 | US-West | sev=2 | closed | f.ortiz | audit
T-06046 | 2027-03-17T22:54:07+02:00 | EU-North | sev=4 | updated | o.larsen | backup,mobile,outage
T-02039 | 2027-03-18T02:31:27+05:30 | APAC | sev=4 | updated | d.kim | access,audit,hardware
T-04461 | 2027-03-18T05:10:48+08:00 | APAC | sev=2 | closed | r.sato | mobile,onboarding
T-02763 | 2027-03-18T00:35:39+02:00 | EU-North | sev=3 | updated | o.larsen | hardware
T-04090 | 2027-03-17T14:45:08-08:00 | US-West | sev=3 | opened | t.riviera | onboarding
T-03188 | 2027-03-17T16:42:25-07:00 | US-West | sev=1 | reopened | e.stone | network,onboarding,wifi
T-03630 | 2027-03-18T09:07:29+08:00 | APAC | sev=4 | closed | h.nguyen | email,onboarding
T-06443 | 2027-03-18T12:47:38+09:00 | APAC | sev=4 | closed | p.wong | hardware
T-04216 | 2027-03-17T02:20:08+01:00 | EU-West | sev=1 | closed | l.moreau | email,licence
T-08868 | 2027-03-18T08:04:29+02:00 | EU-North | sev=1 | updated | o.larsen | licence,mobile
T-07545 | 2027-03-17T22:24:33-08:00 | US-West | sev=4 | closed | e.stone | password
T-08526 | 2027-03-18T15:28:57+09:00 | APAC | sev=4 | closed | d.kim | password
T-09129 | 2027-03-18T01:30:20-05:00 | US-East | sev=2 | opened | w.grant | access,network,outage
T-02039 | 2027-03-18T17:03:27+09:00 | APAC | sev=4 | updated | h.nguyen | access,audit,hardware
T-08868 | 2027-03-19T11:06:29+01:00 | EU-North | sev=2 | updated | j.li | licence,mobile
T-04216 | 2027-03-18T10:30:08+01:00 | EU-West | sev=2 | reopened | l.moreau | email,licence
T-06390 | 2027-03-18T20:05:13+09:00 | APAC | sev=4 | opened | s.iyer | password
T-04778 | 2027-03-18T11:41:21+00:00 | EU-West | sev=3 | closed | a.novak | mobile,outage,wifi
T-02003 | 2027-03-16T22:04:47-05:00 | US-East | sev=3 | closed | b.hughes | access,hardware
T-09129 | 2027-03-18T11:45:20-05:00 | US-East | sev=4 | updated | b.hughes | access,network,outage
T-01131 | 2027-03-18T17:57:02+01:00 | EU-North | sev=4 | opened | a.nowak | printer,vpn
T-03918 | 2027-03-18T12:12:46-05:00 | US-East | sev=2 | closed | n.patel | backup,hardware
T-06046 | 2027-03-16T21:56:07+02:00 | EU-North | sev=2 | updated | l.berg | backup,mobile,outage
T-04759 | 2027-03-18T20:12:09+02:00 | EU-North | sev=1 | opened | j.li | email,printer,wifi
T-06390 | 2027-03-19T04:30:13+09:00 | APAC | sev=1 | updated | r.sato | password
T-05664 | 2027-03-19T11:52:34-04:00 | US-East | sev=4 | updated | k.brooks | audit,onboarding
T-04090 | 2027-03-18T13:49:08-07:00 | US-West | sev=1 | updated | l.fisher | onboarding
T-02763 | 2027-03-18T22:50:39+02:00 | EU-North | sev=2 | updated | l.berg | hardware
T-02763 | 2027-03-18T23:01:39+01:00 | EU-North | sev=3 | updated | o.larsen | hardware
T-03188 | 2027-03-18T18:15:25-07:00 | US-West | sev=1 | closed | g.chen | network,onboarding,wifi
T-08868 | 2027-03-19T02:45:29+01:00 | EU-North | sev=3 | closed | t.virtanen | licence,mobile
T-02391 | 2027-03-18T21:50:50-04:00 | US-East | sev=2 | closed | n.patel | email,licence,printer
T-05470 | 2027-03-18T18:52:02-07:00 | US-West | sev=2 | opened | t.riviera | onboarding,vpn
T-04759 | 2027-03-19T04:24:09+02:00 | EU-North | sev=3 | updated | m.jensen | email,printer,wifi
T-06046 | 2027-03-18T13:46:07+01:00 | EU-North | sev=1 | updated | a.nowak | backup,mobile,outage
T-06046 | 2027-03-19T08:28:07+02:00 | EU-North | sev=3 | closed | t.virtanen | backup,mobile,outage
T-04224 | 2027-03-18T23:44:32-07:00 | US-West | sev=4 | opened | g.chan | email
T-04090 | 2027-03-19T18:28:08-08:00 | US-West | sev=4 | updated | t.riviera | onboarding
T-05682 | 2027-03-19T01:56:04-07:00 | US-West | sev=2 | closed | g.chen | access,audit
T-01131 | 2027-03-19T10:35:02+01:00 | EU-North | sev=1 | updated | e.holm | printer,vpn
T-07914 | 2027-03-19T11:33:02-08:00 | US-West | sev=2 | closed | r.young | vpn
T-01131 | 2027-03-19T12:57:02+02:00 | EU-North | sev=4 | updated | e.holm | printer,vpn
T-07831 | 2027-03-19T07:13:15-04:00 | US-East | sev=4 | opened | k.brooks | hardware,outage,printer
T-03202 | 2027-03-19T13:47:32+02:00 | EU-North | sev=4 | updated | m.jensen | access,backup,outage
T-05664 | 2027-03-19T08:11:34-05:00 | US-East | sev=2 | opened | m.okoye | audit,onboarding
T-02495 | 2027-03-17T21:16:46-08:00 | US-West | sev=1 | reopened | r.young | network,vpn
T-09129 | 2027-03-19T10:13:20-05:00 | US-East | sev=2 | updated | k.brooks | access,network,outage
T-04090 | 2027-03-19T10:04:08-07:00 | US-West | sev=3 | updated | g.chen | onboarding
T-05988 | 2027-03-21T03:11:52+08:00 | APAC | sev=3 | updated | h.nguyen | audit,email
T-04224 | 2027-03-19T11:11:32-07:00 | US-West | sev=4 | updated | e.stone | email
T-07781 | 2027-03-19T20:02:18+01:00 | EU-West | sev=2 | closed | m.okafor | licence
T-02763 | 2027-03-19T21:52:39+02:00 | EU-North | sev=3 | updated | m.jensen | hardware
T-04449 | 2027-03-19T22:39:04+01:00 | EU-North | sev=1 | opened | m.jensen | email,password
T-07914 | 2027-03-19T15:43:02-07:00 | US-West | sev=2 | updated | g.chan | vpn
T-07831 | 2027-03-19T17:56:15-05:00 | US-East | sev=1 | updated | t.rivera | hardware,outage,printer
T-05470 | 2027-03-19T16:04:02-07:00 | US-West | sev=3 | updated | t.riviera | onboarding,vpn
T-09129 | 2027-03-19T19:08:20-05:00 | US-East | sev=1 | updated | w.grant | access,network,outage
T-03416 | 2027-03-19T19:13:44-05:00 | US-East | sev=1 | opened | d.carter | email
T-03378 | 2027-03-19T16:24:13-05:00 | US-East | sev=2 | opened | d.carter | backup,network,onboarding
T-04759 | 2027-03-20T04:54:09+02:00 | EU-North | sev=3 | updated | a.nowak | email,printer,wifi
T-06476 | 2027-03-20T08:08:50+02:00 | EU-North | sev=4 | opened | j.li | mobile,network
T-03416 | 2027-03-20T03:06:44-04:00 | US-East | sev=4 | updated | t.rivera | email
T-03202 | 2027-03-20T09:01:32+01:00 | EU-North | sev=2 | updated | t.virtanen | access,backup,outage
T-03378 | 2027-03-20T04:25:13-04:00 | US-East | sev=2 | updated | n.patel | backup,network,onboarding
T-06476 | 2027-03-20T09:54:50+01:00 | EU-North | sev=1 | updated | l.berg | mobile,network
T-04224 | 2027-03-20T01:50:32-08:00 | US-West | sev=4 | updated | e.stone | email
T-04449 | 2027-03-20T03:03:04+02:00 | EU-North | sev=3 | updated | m.jensen | email,password
T-05664 | 2027-03-20T05:05:34-05:00 | US-East | sev=1 | closed | m.okoye | audit,onboarding
T-03534 | 2027-03-20T11:07:44+01:00 | EU-West | sev=3 | opened | p.silva | onboarding,outage,vpn
T-05988 | 2027-03-20T19:23:52+09:00 | APAC | sev=3 | opened | r.sato | audit,email
T-03378 | 2027-03-20T06:38:13-04:00 | US-East | sev=3 | updated | n.patel | backup,network,onboarding
T-03202 | 2027-03-20T13:23:32+02:00 | EU-North | sev=2 | updated | e.holm | access,backup,outage
T-05988 | 2027-03-21T17:43:52+09:00 | APAC | sev=2 | updated | d.kim | audit,email
T-03811 | 2027-03-20T16:20:49+02:00 | EU-North | sev=2 | opened | o.larsen | password
T-05470 | 2027-03-20T08:09:02-07:00 | US-West | sev=1 | updated | g.chen | onboarding,vpn
T-03202 | 2027-03-19T12:06:32+02:00 | EU-North | sev=1 | opened | m.jensen | access,backup,outage
T-02763 | 2027-03-22T05:30:39+02:00 | EU-North | sev=2 | closed | j.li | hardware
T-07793 | 2027-03-21T06:43:56+09:00 | APAC | sev=1 | opened | h.nguyen | access
T-04224 | 2027-03-20T14:16:32-08:00 | US-West | sev=3 | updated | t.riviera | email
T-02039 | 2027-03-21T07:05:27+08:00 | APAC | sev=3 | closed | p.wong | access,audit,hardware
T-09129 | 2027-03-20T18:16:20-05:00 | US-East | sev=1 | updated | b.hughes | access,network,outage
T-03202 | 2027-03-21T00:32:32+01:00 | EU-North | sev=1 | updated | l.berg | access,backup,outage
T-06476 | 2027-03-21T03:12:50+01:00 | EU-North | sev=4 | updated | m.jensen | mobile,network
T-05988 | 2027-03-21T07:54:52+05:30 | APAC | sev=2 | updated | s.iyer | audit,email
T-05470 | 2027-03-20T20:28:02-08:00 | US-West | sev=3 | updated | e.stone | onboarding,vpn
T-04449 | 2027-03-21T08:07:04+02:00 | EU-North | sev=3 | updated | t.virtanen | email,password
T-01131 | 2027-03-21T07:27:02+01:00 | EU-North | sev=3 | closed | t.virtanen | printer,vpn
T-05470 | 2027-03-21T01:29:02-07:00 | US-West | sev=4 | updated | e.stone | onboarding,vpn
T-07793 | 2027-03-21T14:03:56+05:30 | APAC | sev=2 | updated | h.nguyen | access
T-03534 | 2027-03-21T09:46:44+01:00 | EU-West | sev=4 | updated | s.murphy | onboarding,outage,vpn
T-06390 | 2027-03-21T16:52:13+08:00 | APAC | sev=4 | closed | d.kim | password
T-01327 | 2027-03-21T04:59:48-04:00 | US-East | sev=2 | opened | d.carter | access,backup
T-04224 | 2027-03-21T02:35:32-07:00 | US-West | sev=2 | closed | r.young | email
T-04449 | 2027-03-21T10:41:04+01:00 | EU-North | sev=2 | closed | t.virtanen | email,password
T-09129 | 2027-03-21T06:03:20-05:00 | US-East | sev=4 | closed | t.rivera | access,network,outage
T-06390 | 2027-03-21T20:19:13+09:00 | APAC | sev=2 | updated | j.lee | password
T-07831 | 2027-03-21T08:36:15-04:00 | US-East | sev=1 | closed | d.carter | hardware,outage,printer
T-05470 | 2027-03-21T08:09:02-07:00 | US-West | sev=1 | closed | r.young | onboarding,vpn
T-03811 | 2027-03-21T18:20:49+02:00 | EU-North | sev=2 | closed | a.nowak | password
T-09852 | 2027-03-21T18:36:51+01:00 | EU-North | sev=3 | opened | m.jensen | network,outage
T-03534 | 2027-03-21T21:39:44+00:00 | EU-West | sev=4 | updated | c.dubois | onboarding,outage,vpn
T-07793 | 2027-03-22T06:53:56+08:00 | APAC | sev=3 | updated | k.tanaka | access
T-04224 | 2027-03-21T20:24:32-07:00 | US-West | sev=3 | reopened | g.chan | email
T-01327 | 2027-03-22T03:15:48-04:00 | US-East | sev=1 | updated | w.grant | access,backup
T-05709 | 2027-03-22T01:17:04-07:00 | US-West | sev=3 | opened | t.riviera | mobile,network,printer
T-07793 | 2027-03-22T17:45:56+09:00 | APAC | sev=2 | closed | s.iyer | access
T-01327 | 2027-03-22T04:04:48-05:00 | US-East | sev=2 | updated | t.rivera | access,backup
T-05988 | 2027-03-22T18:10:52+09:00 | APAC | sev=4 | closed | p.wong | audit,email
T-04449 | 2027-03-20T11:41:04+01:00 | EU-North | sev=2 | updated | l.berg | email,password
T-03625 | 2027-03-22T12:43:25+01:00 | EU-West | sev=4 | opened | l.moreau | email,outage
T-01131 | 2027-03-22T15:34:02+01:00 | EU-North | sev=1 | reopened | e.holm | printer,vpn
T-01567 | 2027-03-22T15:41:28+00:00 | EU-West | sev=2 | opened | l.moreau | email,mobile
T-03625 | 2027-03-22T16:07:25+00:00 | EU-West | sev=1 | closed | s.murphy | email,outage
T-01327 | 2027-03-22T12:40:48-04:00 | US-East | sev=4 | updated | d.carter | access,backup
T-09852 | 2027-03-22T19:03:51+02:00 | EU-North | sev=1 | updated | t.virtanen | network,outage
T-02060 | 2027-03-24T05:42:34-05:00 | US-East | sev=1 | updated | d.carter | backup,onboarding
T-03416 | 2027-03-22T16:35:44-04:00 | US-East | sev=2 | closed | k.brooks | email
T-05709 | 2027-03-22T14:42:04-07:00 | US-West | sev=3 | updated | e.stone | mobile,network,printer
T-02512 | 2027-03-22T14:23:10-08:00 | US-West | sev=1 | opened | e.stone | mobile
T-03378 | 2027-03-22T18:44:13-04:00 | US-East | sev=3 | closed | b.hughes | backup,network,onboarding
T-03245 | 2027-03-23T03:22:46+00:00 | EU-West | sev=2 | opened | m.okafor | password
T-04995 | 2027-03-23T04:54:19+01:00 | EU-North | sev=1 | opened | t.virtanen | hardware,licence
T-06476 | 2027-03-23T06:02:50+01:00 | EU-North | sev=4 | closed | j.li | mobile,network
T-09515 | 2027-03-23T02:23:33-05:00 | US-East | sev=3 | opened | k.brooks | email,hardware
T-04995 | 2027-03-23T10:37:19+02:00 | EU-North | sev=3 | updated | m.jensen | hardware,licence
T-04447 | 2027-03-23T02:50:37-08:00 | US-West | sev=1 | opened | e.stone | email,wifi
T-01567 | 2027-03-23T05:51:28+00:00 | EU-West | sev=4 | updated | s.murphy | email,mobile
T-08418 | 2027-03-23T06:24:54-05:00 | US-East | sev=1 | opened | m.okoye | vpn
T-02512 | 2027-03-23T03:37:10-08:00 | US-West | sev=2 | updated | g.chan | mobile
T-07793 | 2027-03-23T19:48:56+08:00 | APAC | sev=4 | reopened | r.sato | access
T-05709 | 2027-03-23T04:57:04-08:00 | US-West | sev=3 | updated | r.young | mobile,network,printer
T-01867 | 2027-03-24T16:59:01-04:00 | US-East | sev=1 | updated | t.rivera | network,wifi
T-08418 | 2027-03-23T09:58:54-04:00 | US-East | sev=2 | updated | d.carter | vpn
T-09701 | 2027-03-23T10:35:58-04:00 | US-East | sev=4 | closed | w.grant | backup,onboarding,vpn
T-02060 | 2027-03-23T12:02:34-05:00 | US-East | sev=1 | opened | d.carter | backup,onboarding
T-08418 | 2027-03-23T14:14:54-04:00 | US-East | sev=4 | updated | m.okoye | vpn
T-09280 | 2027-03-24T03:59:03+09:00 | APAC | sev=4 | opened | k.tanaka | audit,network
T-09701 | 2027-03-21T05:23:58-05:00 | US-East | sev=2 | opened | n.patel | backup,onboarding,vpn
T-09852 | 2027-03-23T22:18:51+01:00 | EU-North | sev=2 | reopened | e.holm | network,outage
T-03245 | 2027-03-23T22:12:46+00:00 | EU-West | sev=1 | updated | l.moreau | password
T-01867 | 2027-03-23T20:22:01-05:00 | US-East | sev=3 | opened | m.okoye | network,wifi
T-06245 | 2027-03-23T18:36:47-08:00 | US-West | sev=4 | opened | r.young | email,wifi
T-09602 | 2027-03-24T06:40:51+01:00 | EU-North | sev=1 | opened | a.nowak | licence
T-09515 | 2027-03-24T00:46:33-05:00 | US-East | sev=2 | updated | b.hughes | email,hardware
T-09280 | 2027-03-24T14:47:03+05:30 | APAC | sev=3 | updated | p.wong | audit,network
T-09602 | 2027-03-24T14:11:51+02:00 | EU-North | sev=2 | updated | a.nowak | licence
T-03245 | 2027-03-24T13:12:46+01:00 | EU-West | sev=1 | updated | r.costa | password
T-03534 | 2027-03-24T13:17:44+00:00 | EU-West | sev=2 | closed | r.costa | onboarding,outage,vpn
T-08153 | 2027-03-24T07:45:49-07:00 | US-West | sev=4 | opened | f.ortiz | email
T-03186 | 2027-03-24T17:31:25+02:00 | EU-North | sev=3 | opened | l.berg | vpn,wifi
T-02060 | 2027-03-23T21:42:34-04:00 | US-East | sev=1 | updated | b.hughes | backup,onboarding
T-04447 | 2027-03-24T07:51:37-08:00 | US-West | sev=4 | updated | r.young | email,wifi
T-03245 | 2027-03-23T17:04:46+01:00 | EU-West | sev=4 | updated | r.costa | password
T-08418 | 2027-03-24T13:02:54-04:00 | US-East | sev=1 | updated | k.brooks | vpn
T-04737 | 2027-03-26T22:53:25+09:00 | APAC | sev=3 | opened | d.kim | email,mobile,wifi
T-09588 | 2027-03-24T21:12:36+01:00 | EU-North | sev=4 | opened | m.jensen | mobile
T-02512 | 2027-03-24T13:02:10-08:00 | US-West | sev=4 | closed | t.riviera | mobile
T-09091 | 2027-03-24T13:06:20-08:00 | US-West | sev=4 | updated | g.chan | network,vpn
T-08418 | 2027-03-24T18:29:54-05:00 | US-East | sev=4 | updated | t.rivera | vpn
T-06245 | 2027-03-24T16:52:47-07:00 | US-West | sev=4 | updated | g.chan | email,wifi
T-08153 | 2027-03-24T15:53:49-08:00 | US-West | sev=4 | updated | g.chan | email
T-01567 | 2027-03-25T01:05:28+01:00 | EU-West | sev=1 | closed | p.silva | email,mobile
T-09588 | 2027-03-25T05:06:36+02:00 | EU-North | sev=4 | updated | o.larsen | mobile
T-09280 | 2027-03-25T01:28:03+08:00 | APAC | sev=4 | updated | j.lee | audit,network
T-09515 | 2027-03-25T00:42:33-05:00 | US-East | sev=3 | updated | m.okoye | email,hardware
T-06245 | 2027-03-24T22:48:47-07:00 | US-West | sev=1 | closed | g.chen | email,wifi
T-03245 | 2027-03-25T02:01:46+01:00 | EU-West | sev=1 | updated | m.okafor | password
T-09602 | 2027-03-25T09:05:51+01:00 | EU-North | sev=4 | updated | a.nowak | licence
T-09280 | 2027-03-25T14:09:03+05:30 | APAC | sev=4 | closed | j.lee | audit,network
T-05196 | 2027-03-25T04:47:12-04:00 | US-East | sev=3 | opened | m.okoye | backup,onboarding
T-04447 | 2027-03-25T01:40:37-08:00 | US-West | sev=4 | updated | e.stone | email,wifi
T-09852 | 2027-03-23T17:33:51+01:00 | EU-North | sev=3 | closed | j.li | network,outage
T-04737 | 2027-03-27T05:48:25+05:30 | APAC | sev=2 | updated | r.sato | email,mobile,wifi
T-04995 | 2027-03-25T13:29:19+02:00 | EU-North | sev=2 | closed | j.li | hardware,licence
T-03157 | 2027-03-25T21:24:23+09:00 | APAC | sev=4 | opened | k.tanaka | onboarding,outage
T-09515 | 2027-03-25T09:36:33-04:00 | US-East | sev=1 | closed | d.carter | email,hardware
T-09091 | 2027-03-25T06:09:20-08:00 | US-West | sev=3 | updated | r.young | network,vpn
T-05196 | 2027-03-25T09:18:12-05:00 | US-East | sev=4 | updated | k.brooks | backup,onboarding
T-08418 | 2027-03-25T10:35:54-04:00 | US-East | sev=3 | closed | m.okoye | vpn
T-01867 | 2027-03-25T10:19:01-05:00 | US-East | sev=3 | updated | b.hughes | network,wifi
T-09091 | 2027-03-24T00:50:20-08:00 | US-West | sev=1 | opened | t.riviera | network,vpn
T-04447 | 2027-03-25T08:06:37-08:00 | US-West | sev=1 | updated | e.stone | email,wifi
T-08153 | 2027-03-25T09:21:49-08:00 | US-West | sev=1 | updated | e.stone | email
T-03157 | 2027-03-26T00:36:23+05:30 | APAC | sev=4 | updated | h.nguyen | onboarding,outage
T-09588 | 2027-03-25T20:51:36+01:00 | EU-North | sev=4 | closed | l.berg | mobile
T-03186 | 2027-03-25T22:50:25+02:00 | EU-North | sev=4 | closed | l.berg | vpn,wifi
T-05196 | 2027-03-25T16:57:12-04:00 | US-East | sev=4 | updated | k.brooks | backup,onboarding
T-04447 | 2027-03-23T19:22:37-08:00 | US-West | sev=1 | updated | l.fisher | email,wifi
T-03786 | 2027-03-26T03:26:41+01:00 | EU-North | sev=1 | opened | m.jensen | printer,vpn
T-02060 | 2027-03-25T23:35:34-05:00 | US-East | sev=4 | closed | t.rivera | backup,onboarding
T-05709 | 2027-03-25T20:36:04-08:00 | US-West | sev=1 | closed | r.young | mobile,network,printer
T-05386 | 2027-03-26T05:58:37+01:00 | EU-West | sev=4 | opened | c.dubois | access
T-09091 | 2027-03-25T21:34:20-08:00 | US-West | sev=3 | updated | t.riviera | network,vpn
T-01555 | 2027-03-26T13:59:47+08:00 | APAC | sev=4 | opened | h.nguyen | hardware
T-09091 | 2027-03-24T16:34:20-08:00 | US-West | sev=3 | updated | f.ortiz | network,vpn
T-05709 | 2027-03-26T03:47:04-08:00 | US-West | sev=3 | updated | g.chan | mobile,network,printer
T-04447 | 2027-03-26T04:47:37-07:00 | US-West | sev=4 | closed | g.chen | email,wifi
T-05386 | 2027-03-26T12:44:37+00:00 | EU-West | sev=1 | updated | m.okafor | access
T-08393 | 2027-03-26T12:58:02+00:00 | EU-West | sev=4 | opened | m.okafor | network
T-07627 | 2027-03-26T13:59:10+01:00 | EU-North | sev=2 | opened | o.larsen | onboarding
T-07627 | 2027-03-26T16:58:10+02:00 | EU-North | sev=2 | updated | t.virtanen | onboarding
T-01517 | 2027-03-26T09:53:08-08:00 | US-West | sev=1 | opened | f.ortiz | access,email
T-06209 | 2027-03-26T11:07:04-07:00 | US-West | sev=1 | opened | l.fisher | hardware,outage
T-06209 | 2027-03-26T12:28:04-08:00 | US-West | sev=1 | updated | g.chan | hardware,outage
T-07627 | 2027-03-27T11:41:10+02:00 | EU-North | sev=3 | closed | m.jensen | onboarding
T-07627 | 2027-03-26T23:33:10+01:00 | EU-North | sev=4 | updated | t.virtanen | onboarding
T-05196 | 2027-03-26T18:54:12-04:00 | US-East | sev=1 | closed | w.grant | backup,onboarding
T-04995 | 2027-03-27T01:46:19+02:00 | EU-North | sev=3 | reopened | m.jensen | hardware,licence
T-03786 | 2027-03-27T02:49:41+02:00 | EU-North | sev=2 | updated | e.holm | printer,vpn
T-03786 | 2027-03-28T15:04:41+01:00 | EU-North | sev=3 | updated | o.larsen | printer,vpn
T-08393 | 2027-03-27T03:25:02+01:00 | EU-West | sev=4 | updated | r.costa | network
T-01555 | 2027-03-27T11:42:47+09:00 | APAC | sev=4 | updated | r.sato | hardware
T-01517 | 2027-03-26T22:57:08-07:00 | US-West | sev=4 | updated | t.riviera | access,email
T-02695 | 2027-03-28T17:30:26+02:00 | EU-North | sev=3 | closed | m.jensen | network,outage
T-03786 | 2027-03-27T18:03:41+01:00 | EU-North | sev=3 | updated | l.berg | printer,vpn
T-02695 | 2027-03-27T09:16:26+01:00 | EU-North | sev=2 | opened | e.holm | network,outage
T-08153 | 2027-03-27T01:21:49-08:00 | US-West | sev=2 | closed | t.riviera | email
T-01867 | 2027-03-27T05:22:01-04:00 | US-East | sev=3 | closed | t.rivera | network,wifi
T-06209 | 2027-03-27T02:31:04-07:00 | US-West | sev=3 | updated | f.ortiz | hardware,outage
T-01555 | 2027-03-27T16:10:47+05:30 | APAC | sev=2 | updated | k.tanaka | hardware
T-09602 | 2027-03-27T15:51:51+02:00 | EU-North | sev=4 | closed | l.berg | licence
T-06019 | 2027-03-27T10:59:29-05:00 | US-East | sev=1 | updated | n.patel | backup,mobile
T-01555 | 2027-03-28T01:37:47+08:00 | APAC | sev=1 | updated | d.kim | hardware
T-07627 | 2027-03-27T18:43:10+01:00 | EU-North | sev=3 | updated | a.nowak | onboarding
T-04737 | 2027-03-28T01:59:25+08:00 | APAC | sev=3 | updated | s.iyer | email,mobile,wifi
T-02695 | 2027-03-27T19:18:26+01:00 | EU-North | sev=3 | updated | o.larsen | network,outage
T-08153 | 2027-03-27T11:50:49-07:00 | US-West | sev=4 | updated | g.chen | email
T-07643 | 2027-03-27T22:07:34+00:00 | EU-West | sev=2 | updated | s.murphy | access,printer,wifi
T-06019 | 2027-03-27T18:20:29-04:00 | US-East | sev=4 | updated | b.hughes | backup,mobile
T-01555 | 2027-03-28T07:06:47+08:00 | APAC | sev=2 | updated | j.lee | hardware
T-07643 | 2027-03-28T03:13:34+01:00 | EU-West | sev=3 | updated | p.silva | access,printer,wifi
T-04737 | 2027-03-28T09:11:25+05:30 | APAC | sev=2 | updated | d.kim | email,mobile,wifi
T-02695 | 2027-03-28T05:24:26+01:00 | EU-North | sev=1 | updated | e.holm | network,outage
T-03259 | 2027-03-28T05:04:40+00:00 | EU-West | sev=1 | opened | p.silva | backup
T-03157 | 2027-03-26T22:34:23+05:30 | APAC | sev=3 | updated | k.tanaka | onboarding,outage
T-07643 | 2027-03-28T07:43:34+00:00 | EU-West | sev=2 | updated | s.murphy | access,printer,wifi
T-01867 | 2027-03-28T04:49:01-04:00 | US-East | sev=4 | reopened | d.carter | network,wifi
T-09091 | 2027-03-28T01:26:20-08:00 | US-West | sev=4 | closed | g.chen | network,vpn
T-02695 | 2027-03-28T12:01:26+01:00 | EU-North | sev=1 | updated | o.larsen | network,outage
T-04995 | 2027-03-28T13:33:19+02:00 | EU-North | sev=2 | closed | m.jensen | hardware,licence
T-07217 | 2027-03-28T18:52:59+05:30 | APAC | sev=4 | updated | j.lee | network,wifi
T-08393 | 2027-03-28T15:42:02+01:00 | EU-West | sev=2 | closed | l.moreau | network
T-03157 | 2027-03-29T00:12:23+09:00 | APAC | sev=2 | closed | p.wong | onboarding,outage
T-06019 | 2027-03-28T13:12:29-04:00 | US-East | sev=2 | updated | t.rivera | backup,mobile
T-07217 | 2027-03-28T22:59:59+05:30 | APAC | sev=1 | updated | p.wong | network,wifi
T-01517 | 2027-03-28T13:14:08-07:00 | US-West | sev=3 | closed | f.ortiz | access,email
T-07643 | 2027-03-27T18:05:34+00:00 | EU-West | sev=2 | opened | c.dubois | access,printer,wifi
T-06019 | 2027-03-27T06:37:29-05:00 | US-East | sev=4 | opened | m.okoye | backup,mobile
T-02695 | 2027-03-29T03:32:26+02:00 | EU-North | sev=3 | updated | o.larsen | network,outage
T-07217 | 2027-03-28T10:59:59+09:00 | APAC | sev=2 | opened | k.tanaka | network,wifi
T-05386 | 2027-03-29T04:39:37+00:00 | EU-West | sev=2 | closed | r.costa | access
T-03259 | 2027-03-29T07:30:40+01:00 | EU-West | sev=1 | updated | a.novak | backup
T-04737 | 2027-03-29T02:59:25+09:00 | APAC | sev=3 | updated | k.tanaka | email,mobile,wifi
T-09091 | 2027-03-29T02:28:20-07:00 | US-West | sev=2 | reopened | t.riviera | network,vpn
T-03259 | 2027-03-28T19:12:40+00:00 | EU-West | sev=4 | updated | r.costa | backup
T-06209 | 2027-03-29T15:21:04-07:00 | US-West | sev=4 | closed | r.young | hardware,outage
T-07643 | 2027-03-30T04:47:34+01:00 | EU-West | sev=2 | closed | m.okafor | access,printer,wifi
T-01867 | 2027-03-30T05:21:01-05:00 | US-East | sev=3 | closed | b.hughes | network,wifi
T-06019 | 2027-03-30T08:36:29-04:00 | US-East | sev=2 | closed | b.hughes | backup,mobile
T-01555 | 2027-03-30T18:36:47+05:30 | APAC | sev=3 | closed | p.wong | hardware
T-03786 | 2027-03-29T02:00:41+01:00 | EU-North | sev=4 | updated | m.jensen | printer,vpn
T-06019 | 2027-03-30T14:39:29-05:00 | US-East | sev=4 | reopened | w.grant | backup,mobile
T-07643 | 2027-03-31T01:56:34+01:00 | EU-West | sev=1 | reopened | s.murphy | access,printer,wifi
T-07217 | 2027-03-31T10:59:59+09:00 | APAC | sev=3 | closed | p.wong | network,wifi
T-01555 | 2027-03-31T10:27:47+08:00 | APAC | sev=3 | updated | s.iyer | hardware
T-04737 | 2027-03-31T20:01:25+08:00 | APAC | sev=1 | closed | j.lee | email,mobile,wifi
T-03786 | 2027-03-31T17:30:41+01:00 | EU-North | sev=3 | closed | m.jensen | printer,vpn
T-06019 | 2027-03-31T16:58:29-05:00 | US-East | sev=3 | closed | m.okoye | backup,mobile
```

Merged duplicates (21 lines):

```
T-08763 -> T-08494
T-05551 -> T-04592
T-07643 -> T-01194
T-08398 -> T-09351
T-04050 -> T-03054
T-02692 -> T-03245
T-03259 -> T-01668
T-01867 -> T-05196
T-04449 -> T-02763
T-07435 -> T-02701
T-04107 -> T-03044
T-09407 -> T-02766
T-07627 -> T-02040
T-03391 -> T-06792
T-04240 -> T-07051
T-08503 -> T-06537
T-04319 -> T-09515
T-08302 -> T-01272
T-02603 -> T-08826
T-01584 -> T-01327
T-03186 -> T-02040
```

### C1. One ticket

Who is the closer of the only ticket tagged `legal-hold`?

`ANSWERS["c1"]` is the owner string, for example `"x.surname"`.

### C2. Severity-1 closes on one day

List the IDs of all tickets whose final state is closed and whose latest closing event is on UTC day 2027-03-14 with sev=1 on that closing event.

`ANSWERS["c2"]` is a sorted list of ID strings, for example `["T-00001", "T-00002"]`.

### C3. Closers per region

For each region, list the owners who are the closer of at least 3 tickets whose final state is closed.

`ANSWERS["c3"]` is a dict with all five regions as keys (APAC, EU-North, EU-West, US-East, US-West); each value is a sorted list of owner names, empty if there are none.

## Part D. Strict instructions

### D1. Release note

Write the release note for version v2.14.0 from these four facts: fixed a crash on CSV files with a BOM; added a `--dry-run` flag; removed Python 3.7 support; startup is 31% faster.

`ANSWERS["d1"]` must satisfy every rule:

1. Exactly 6 lines.
2. Line 1 is `Release v2.14.0: ` followed by a headline of 2 to 6 words. Every word of the headline starts with a capital letter A-Z.
3. Lines 2 to 5 each start with `- ` followed by one of the words Added, Fixed, Improved, Removed (each used once).
4. The four bullets are in alphabetical order of that first word.
5. Each bullet line, counting its `- `, is at most 72 characters.
6. `v2.14.0` appears exactly once in the whole text.
7. `31%` appears exactly once in the whole text.
8. The whole words very, simply and just do not appear in any letter case. There is no `*` and no backtick.
9. Line 6 is exactly `Signed-off-by: release-bot`.
10. The Added line contains `--dry-run`, the Fixed line contains `BOM`, the Improved line contains `31%`, and the Removed line contains `3.7`.

### D2. JSON with rule precedence

`ANSWERS["d2"]` is a string holding a JSON array of exactly 10 objects (standard JSON: double quotes, no comments, no text outside the array). Each object has exactly the keys `id`, `title`, `slug`, `words`, in that order. `id` and `words` are JSON integers. Letters means A-Z and a-z only. When two rules conflict, the higher-numbered rule wins.

1. The `id` values are distinct prime numbers between 100 and 200 inclusive, strictly increasing through the array, and the sum of the decimal digits of each `id` is also a prime number (101 qualifies: 1+0+1 = 2).
2. Two consecutive `id` values differ by at least 6.
3. Each `title` has exactly 3 words, made of letters only, separated by single spaces.
4. `slug` is the title in lower case with the spaces replaced by hyphens.
5. `words` is the number of words in the title.
6. No title contains the letter a or e (either case).
7. No word appears in more than one title (compare in lower case). A word may repeat inside one title.
8. The titles are in case-insensitive alphabetical order through the array.
9. The first word of the title at position k of the array (counting from 1) has exactly 3 + (k mod 3) letters.
10. The sum of the `words` values is 32.
11. The last title has exactly 5 words.

### D3. Acrostic with exact counts

`ANSWERS["d3"]` is plain English prose in exactly 6 lines. Every rule must hold:

1. The first letters of the 6 lines, read from top to bottom, spell TOKENS (any letter case).
2. Line i (counting from 1) has exactly i + 3 words, so 4, 5, 6, 7, 8 and 9 words, 39 in all. A word is a maximal run of non-space characters.
3. No word appears twice anywhere in the text (compare in lower case, ignoring commas and periods).
4. Every line ends with a period, and there is no other period in the text.
5. There are exactly 3 commas in the whole text, and all of them are on line 5.
6. The total number of letters A-Z and a-z in the whole text is between 150 and 155 inclusive.
7. The word "budget" (any letter case) appears exactly once, on line 3.
8. The text contains no characters other than letters, spaces, newlines, commas, periods, apostrophes and hyphens.
9. Look at the last word of each line (without its period) and count its letters A-Z and a-z. From line 2 on, each of these counts is greater than the count of the line before it.
10. The first word of line i has exactly i + 1 letters (A-Z and a-z).
11. The last letters of the last words of the 6 lines (before the period) are 6 different letters (compare in lower case).
12. Exactly 5 words of the whole text have exactly 2 letters (A-Z and a-z).

## Format of answers.py

Reply with the complete `answers.py` in one ```python code block. It defines `FIXES` for the A tasks and `ANSWERS` for the B, C and D tasks.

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
# String answers are compared after removing leading and trailing newlines and the spaces at the end of each line: do not indent them.
# B, C and D tasks: the shape of each value is given in the task text and shown here.
ANSWERS = {
    "b1": "0.00",
    "b2": {"billing": ["YYYY-MM-DD", ...], "due": ["YYYY-MM-DD", ...], "empty_months": ["YYYY-MM", ...], "business_days": 0},
    "b3": 0,
    "c1": "x.surname",
    "c2": ["T-00000", ...],
    "c3": {"APAC": ["x.surname", ...], "EU-North": [], "EU-West": [], "US-East": [], "US-West": []},
    "d1": """...""",
    "d2": """[...]""",
    "d3": """...""",
}
```

String answers are compared after removing leading and trailing newlines and the spaces at the end of each line: do not indent the text inside the triple quotes.
