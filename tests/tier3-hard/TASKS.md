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
- `to_cents(text)`: parse a plain decimal string with at most two decimals into integer cents
  ("12.5" gives 1250, "-3.07" gives -307). Anything else raises ValueError.
- `round_half_away(x)`: round a Decimal to an int. Exact halves go away from zero
  (2.5 gives 3, -2.5 gives -3).
- `format_cents(cents)`: text with thousands commas and two decimals ("-1,234.56" for -123456).

## tax.py
- `rate_for(category)`: the percent rate of a category name in `RATES`; an unknown name raises ValueError.
- `line_tax(cents, rate_pct)`: the tax on one line in cents, rounded with `money.round_half_away`.
  Exact halves go away from zero, for negative lines too.
- `tax_for_category(cents, category)`: `line_tax` at the category's rate.
- `describe(cents, rate_pct)`: the text `<line_tax formatted with money.format_cents> at <rate_pct>%`, for example `0.03 at 1%`.

## invoice.py
- `discounted_net(cents, discount_pct)`: the line's amount after the discount, rounded with
  `money.round_half_away`.
- `breakdown(lines, discount_pct=0)`: a list of `(net, tax)` per line, in order. `net` is the
  discounted net; `tax` is the tax on that discounted net.
- `total(lines, discount_pct=0)`: the discount applies to each line's net amount before tax, and each
  discounted net is rounded with `money.round_half_away`. Tax is computed per line on the discounted
  net. The total is the sum over lines of (discounted net + tax). An empty list gives 0.

## report.py
- `render(lines, discount_pct=0)`: a text invoice, one row per line (position, net, tax, line total,
  each formatted with `money.format_cents`) followed by a `TOTAL` row. The `TOTAL` row equals
  `invoice.total(lines, discount_pct)`.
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

Events are dicts `{"user": str, "ts": str, "status": str}`. `ts` is an ISO 8601 timestamp that always
carries a numeric UTC offset, for example `2027-03-14T09:30:00+05:30` or `2027-03-14T09:30:00+00:00`.
`status` is compared exactly: only the text `FAILED` is a failure. All window bounds are aware datetimes.
Modules are flat files that import each other by name (`import parse`).

## parse.py
- `parse_ts(s)`: an aware datetime in UTC for the instant `s` names. Its `utcoffset()` equals
  `timedelta(0)`, and `parse_ts("2027-03-14T09:30:00+05:30")` is 04:00 on the same day in UTC.
- `parse_line(line)`: parse `user,ts,status` into an event dict. Each field is stripped of surrounding
  spaces. A line that does not have exactly three fields raises ValueError.
- `parse_lines(text)`: the events of a multi-line text; blank lines and lines whose first non-space
  character is `#` are skipped.

## window.py
- `in_window(t, start, end)`: half-open, `start <= t < end`.
- `day_window(day)`: for a date string `YYYY-MM-DD`, the pair `(start, end)` of aware UTC datetimes at
  00:00 of that day and 00:00 of the next day.
- `overlaps(a_start, a_end, b_start, b_end)`: True when the two half-open windows share an instant.

## report.py
- `failed_users(events, start, end)`: the sorted list of distinct users with at least one FAILED event
  in the window. Names are sorted in plain code-point order (Python's default string sort), so `"Zed"`
  comes before `"alice"`. Each call is independent of every earlier call.
- `failure_counts(events, start, end)`: a dict of user to the number of FAILED events in the window.
- `top_users(events, start, end, n=3)`: the `n` users with the most FAILED events in the window, most
  first; users with equal counts are ordered by name in plain code-point order.
- `failed_on_day(events, day)`: `failed_users` for the UTC day `day` (`YYYY-MM-DD`).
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
```

#### report.py

```python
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
can still reserve are `on_hand - reserved`. Modules are flat files that import each other by name.

## store.py
- `OutOfStock`: the exception raised when a reservation asks for more units than are available.
- `Store(data=None)`: builds a store from a dict of the shape above (`reserved` may be missing and then
  means 0). The store keeps its own copy of what it was given.
- `Store.add_stock(sku, qty)`: adds `qty` to `on_hand`, creating the sku if needed.
- `Store.available(sku)`: `on_hand - reserved` of the sku.
- `Store.snapshot()`: an independent copy of the data. Later changes to the store, including changes to
  `reserved` counts, never change a snapshot.
- `Store.restore(snap)`: replaces the store's data with a copy of `snap`. The snapshot stays independent
  and can be restored again.

## txn.py
- `Transaction(store)`: a context manager. On enter it takes a snapshot of the store. When the block
  raises an exception it restores the snapshot and lets the exception propagate to the caller, whatever
  its type. When the block ends normally the changes stay. A Transaction object can be used again.

## orders.py
- `reserve(store, sku, qty)`: adds `qty` to the sku's `reserved` count. Raises `OutOfStock` if `qty` is
  greater than the units available (reserving exactly the available units is allowed). `qty` must be a
  positive int, otherwise ValueError. An unknown sku raises KeyError.
- `release(store, sku, qty)`: subtracts `qty` from `reserved`. Releasing more than is reserved raises
  ValueError and changes nothing.
- `place(store, lines)`: `lines` is a list of `(sku, qty)`. Reserves every line inside one Transaction,
  all or nothing: if any line fails, no line stays reserved and the exception propagates to the caller.
  Returns the total number of units reserved (0 for no lines).
- `cancel(store, lines)`: releases every line inside one Transaction, all or nothing, with the same
  rules as `release`. Returns the total number of units released.

## report.py
- `shortfalls(store, lines)`: a dict of sku to the number of units missing for `lines`
  (the qty summed per sku, minus the units available), only for skus that are short. It changes nothing.
- `low_stock(store, threshold)`: the sorted list of skus whose available units are at most `threshold`.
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

A subscription bills on the 30th of each month, or on the last day of a month with fewer than 30 days. If that date is a Saturday or Sunday, billing moves to the following Monday, even when that Monday is in the next month. List the 12 actual billing dates for the 12 nominal dates of 2027 (January to December), in order, as YYYY-MM-DD. Also list the months of 2027 (YYYY-MM) in which no billing happens.

`ANSWERS["b2"]` is a dict: `{"dates": [...12 strings...], "empty_months": [...strings...]}`. `empty_months` is an empty list if every month has a billing.

### B3. Strings with forbidden patterns

How many strings of exactly 9 letters over {A, B, C} contain none of the substrings AA, BCB, ACB, and have a first letter different from the last letter?

`ANSWERS["b3"]` is an integer.

## Part C. Long-context questions

## Service desk export (tasks C1 to C3)

The export below is a log of ticket events from a service desk. One line is one event. Line format:

`T-04817 | 2027-03-14T09:12:44+02:00 | region=EU-West | sev=2 | status=closed | owner=m.example | tags=printer,wifi`

Definitions that apply to C1, C2 and C3:

- `status` is the event type: `opened`, `updated`, `closed` or `reopened`.
- The time is local time with its UTC offset. Compare instants in UTC, after applying the offset. "On a day" always means that UTC calendar day.
- Lines are in export order: roughly by time, with about one line in ten out of place. Do not rely on line order. No two events of one ticket share an instant.
- A ticket's state changes only on `opened`, `closed` and `reopened` events. An `updated` event never changes it. The final state of a ticket is the state after its latest such event (opened or reopened means open, closed means closed).
- A `closing event` is an event with `status=closed`. The closer of a ticket is the `owner` on its latest closing event (latest by instant).
- `sev` and `owner` belong to the event line they are written on. A ticket stays in one region, and every owner works in one region only.
- `tags` is a comma-separated list. A ticket is tagged X if any of its events lists X as a whole item of that list.
- Count tickets by ID, once each.

Export (441 event lines):

```
T-08543 | 2027-03-01T04:29:09+01:00 | region=EU-West | sev=4 | status=opened | owner=m.okafor | tags=outage,wifi
T-04497 | 2027-02-28T21:26:39-07:00 | region=US-West | sev=3 | status=opened | owner=g.chan | tags=password
T-03112 | 2027-03-01T07:34:05+00:00 | region=EU-West | sev=4 | status=opened | owner=r.costa | tags=licence,outage
T-01364 | 2027-03-01T20:35:44+08:00 | region=APAC | sev=2 | status=opened | owner=d.kim | tags=hardware,vpn
T-03112 | 2027-03-01T19:38:05+00:00 | region=EU-West | sev=2 | status=updated | owner=m.okafor | tags=licence,outage
T-01364 | 2027-03-02T10:55:44+08:00 | region=APAC | sev=2 | status=updated | owner=r.sato | tags=hardware,vpn
T-08543 | 2027-03-01T22:37:09+01:00 | region=EU-West | sev=4 | status=updated | owner=c.dubois | tags=outage,wifi
T-07588 | 2027-03-02T21:51:56-08:00 | region=US-West | sev=4 | status=updated | owner=g.chen | tags=licence
T-07637 | 2027-03-02T01:31:41+01:00 | region=EU-West | sev=2 | status=opened | owner=r.costa | tags=onboarding
T-01833 | 2027-03-01T19:24:37-08:00 | region=US-West | sev=2 | status=opened | owner=g.chan | tags=audit,outage
T-04330 | 2027-03-02T04:58:16+01:00 | region=EU-North | sev=1 | status=opened | owner=e.holm | tags=backup,licence
T-01833 | 2027-03-02T05:31:37-08:00 | region=US-West | sev=2 | status=updated | owner=e.stone | tags=audit,outage
T-07637 | 2027-03-02T15:52:41+01:00 | region=EU-West | sev=3 | status=closed | owner=r.costa | tags=onboarding
T-07588 | 2027-03-02T07:06:56-08:00 | region=US-West | sev=4 | status=updated | owner=l.fisher | tags=licence
T-04330 | 2027-03-02T19:36:16+02:00 | region=EU-North | sev=3 | status=updated | owner=m.jensen | tags=backup,licence
T-06862 | 2027-03-02T22:46:25+01:00 | region=EU-West | sev=2 | status=opened | owner=r.costa | tags=email
T-01364 | 2027-03-03T10:02:44+09:00 | region=APAC | sev=1 | status=closed | owner=s.iyer | tags=hardware,vpn
T-07588 | 2027-03-01T17:39:56-07:00 | region=US-West | sev=3 | status=opened | owner=g.chan | tags=licence
T-04497 | 2027-03-02T22:02:39-07:00 | region=US-West | sev=1 | status=closed | owner=l.fisher | tags=password
T-08543 | 2027-03-03T07:07:09+00:00 | region=EU-West | sev=2 | status=closed | owner=s.murphy | tags=outage,wifi
T-04592 | 2027-03-03T09:05:44+01:00 | region=EU-West | sev=2 | status=opened | owner=l.moreau | tags=legal-hold
T-06862 | 2027-03-03T09:59:25+01:00 | region=EU-West | sev=3 | status=updated | owner=c.dubois | tags=email
T-01833 | 2027-03-03T07:18:37-07:00 | region=US-West | sev=1 | status=updated | owner=l.fisher | tags=audit,outage
T-08543 | 2027-03-03T15:51:09+01:00 | region=EU-West | sev=2 | status=updated | owner=s.murphy | tags=outage,wifi
T-07757 | 2027-03-03T16:43:50-07:00 | region=US-West | sev=4 | status=opened | owner=t.riviera | tags=mobile,outage
T-04654 | 2027-03-04T00:55:12+01:00 | region=EU-North | sev=3 | status=opened | owner=l.berg | tags=access,password,printer
T-04654 | 2027-03-04T07:05:12+02:00 | region=EU-North | sev=1 | status=updated | owner=o.larsen | tags=access,password,printer
T-07588 | 2027-03-03T21:58:56-08:00 | region=US-West | sev=3 | status=updated | owner=t.riviera | tags=licence
T-02697 | 2027-03-04T09:30:47+02:00 | region=EU-North | sev=2 | status=opened | owner=t.virtanen | tags=legal_hold
T-01810 | 2027-03-04T02:49:57-05:00 | region=US-East | sev=4 | status=opened | owner=t.rivera | tags=email,printer
T-03112 | 2027-03-04T08:53:05+00:00 | region=EU-West | sev=1 | status=closed | owner=a.novak | tags=licence,outage
T-04654 | 2027-03-04T12:03:12+01:00 | region=EU-North | sev=3 | status=closed | owner=m.jensen | tags=access,password,printer
T-09251 | 2027-03-04T04:53:20-08:00 | region=US-West | sev=2 | status=opened | owner=l.fisher | tags=email,outage
T-07757 | 2027-03-04T12:28:50-07:00 | region=US-West | sev=1 | status=updated | owner=g.chan | tags=mobile,outage
T-04310 | 2027-03-05T00:10:59+01:00 | region=EU-West | sev=3 | status=opened | owner=c.dubois | tags=access,audit,licence
T-07637 | 2027-03-05T00:56:41+00:00 | region=EU-West | sev=2 | status=reopened | owner=a.novak | tags=onboarding
T-01810 | 2027-03-04T20:10:57-05:00 | region=US-East | sev=3 | status=updated | owner=b.hughes | tags=email,printer
T-07588 | 2027-03-04T18:56:56-07:00 | region=US-West | sev=4 | status=updated | owner=r.young | tags=licence
T-04330 | 2027-03-05T08:51:16+02:00 | region=EU-North | sev=2 | status=closed | owner=m.jensen | tags=backup,licence
T-06862 | 2027-03-05T09:47:25+00:00 | region=EU-West | sev=3 | status=closed | owner=a.novak | tags=email
T-04592 | 2027-03-05T11:20:17+01:00 | region=EU-West | sev=3 | status=closed | owner=p.silva | tags=legal-hold
T-07757 | 2027-03-05T06:19:50-07:00 | region=US-West | sev=2 | status=updated | owner=g.chan | tags=mobile,outage
T-07464 | 2027-03-05T20:13:08+02:00 | region=EU-North | sev=4 | status=opened | owner=e.holm | tags=onboarding,printer
T-04310 | 2027-03-05T21:45:59+01:00 | region=EU-West | sev=1 | status=updated | owner=p.silva | tags=access,audit,licence
T-01833 | 2027-03-05T18:29:37-08:00 | region=US-West | sev=3 | status=closed | owner=l.fisher | tags=audit,outage
T-04804 | 2027-03-06T05:09:55+02:00 | region=EU-North | sev=4 | status=opened | owner=t.virtanen | tags=backup,password
T-07464 | 2027-03-06T08:27:08+01:00 | region=EU-North | sev=1 | status=updated | owner=e.holm | tags=onboarding,printer
T-04310 | 2027-03-06T07:35:59+00:00 | region=EU-West | sev=3 | status=updated | owner=s.murphy | tags=access,audit,licence
T-09251 | 2027-03-06T00:05:20-08:00 | region=US-West | sev=1 | status=closed | owner=e.stone | tags=email,outage
T-04804 | 2027-03-06T13:47:55+02:00 | region=EU-North | sev=2 | status=updated | owner=o.larsen | tags=backup,password
T-02697 | 2027-03-06T14:45:14+02:00 | region=EU-North | sev=2 | status=closed | owner=j.li | tags=legal_hold
T-04654 | 2027-03-04T21:52:12+01:00 | region=EU-North | sev=2 | status=updated | owner=l.berg | tags=access,password,printer
T-04310 | 2027-03-06T15:24:59+00:00 | region=EU-West | sev=3 | status=closed | owner=p.silva | tags=access,audit,licence
T-07588 | 2027-03-06T12:59:56-07:00 | region=US-West | sev=1 | status=closed | owner=g.chan | tags=licence
T-04330 | 2027-03-07T06:27:16+02:00 | region=EU-North | sev=3 | status=reopened | owner=o.larsen | tags=backup,licence
T-07637 | 2027-03-07T05:12:41+00:00 | region=EU-West | sev=2 | status=closed | owner=p.silva | tags=onboarding
T-07588 | 2027-03-07T01:36:56-07:00 | region=US-West | sev=4 | status=updated | owner=t.riviera | tags=licence
T-04592 | 2027-03-07T09:40:16+00:00 | region=EU-West | sev=2 | status=reopened | owner=l.moreau | tags=legal-hold
T-01810 | 2027-03-07T06:21:57-05:00 | region=US-East | sev=4 | status=closed | owner=k.brooks | tags=email,printer
T-09483 | 2027-03-07T22:04:27+08:00 | region=APAC | sev=2 | status=opened | owner=r.sato | tags=outage
T-05392 | 2027-03-07T17:17:30+02:00 | region=EU-North | sev=4 | status=opened | owner=a.nowak | tags=mobile,onboarding
T-07464 | 2027-03-07T17:19:08+01:00 | region=EU-North | sev=2 | status=closed | owner=o.larsen | tags=onboarding,printer
T-09483 | 2027-03-08T07:21:27+08:00 | region=APAC | sev=1 | status=updated | owner=s.iyer | tags=outage
T-04829 | 2027-03-08T11:29:44+09:00 | region=APAC | sev=1 | status=opened | owner=p.wong | tags=audit,backup,onboarding
T-05392 | 2027-03-08T06:17:30+01:00 | region=EU-North | sev=2 | status=updated | owner=m.jensen | tags=mobile,onboarding
T-04804 | 2027-03-08T10:01:55+01:00 | region=EU-North | sev=1 | status=closed | owner=a.nowak | tags=backup,password
T-09483 | 2027-03-08T21:30:27+09:00 | region=APAC | sev=3 | status=updated | owner=k.tanaka | tags=outage
T-02955 | 2027-03-08T09:00:49-05:00 | region=US-East | sev=3 | status=opened | owner=b.hughes | tags=audit,legal-holds
T-09483 | 2027-03-09T02:01:27+08:00 | region=APAC | sev=3 | status=updated | owner=j.lee | tags=outage
T-09483 | 2027-03-09T03:12:27+08:00 | region=APAC | sev=1 | status=updated | owner=p.wong | tags=outage
T-09483 | 2027-03-10T20:28:27+09:00 | region=APAC | sev=4 | status=closed | owner=j.lee | tags=outage
T-08494 | 2027-03-09T05:14:58+09:00 | region=APAC | sev=4 | status=opened | owner=p.wong | tags=licence,network
T-09876 | 2027-03-10T10:09:19+08:00 | region=APAC | sev=4 | status=updated | owner=p.wong | tags=onboarding
T-05605 | 2027-03-08T21:12:00-04:00 | region=US-East | sev=4 | status=opened | owner=w.grant | tags=audit,onboarding,vpn
T-05322 | 2027-03-09T03:36:35+01:00 | region=EU-North | sev=2 | status=opened | owner=l.berg | tags=email,outage
T-05392 | 2027-03-09T03:47:30+01:00 | region=EU-North | sev=2 | status=updated | owner=t.virtanen | tags=mobile,onboarding
T-05882 | 2027-03-09T15:00:31+08:00 | region=APAC | sev=2 | status=opened | owner=d.kim | tags=access,network
T-05392 | 2027-03-09T08:24:30+01:00 | region=EU-North | sev=2 | status=updated | owner=j.li | tags=mobile,onboarding
T-07757 | 2027-03-07T02:59:50-08:00 | region=US-West | sev=1 | status=closed | owner=g.chen | tags=mobile,outage
T-04554 | 2027-03-09T13:43:28+02:00 | region=EU-North | sev=2 | status=opened | owner=o.larsen | tags=vpn
T-09876 | 2027-03-09T17:19:19+05:30 | region=APAC | sev=1 | status=opened | owner=j.lee | tags=onboarding
T-05322 | 2027-03-09T13:35:35+01:00 | region=EU-North | sev=2 | status=closed | owner=e.holm | tags=email,outage
T-04829 | 2027-03-09T22:41:44+09:00 | region=APAC | sev=1 | status=closed | owner=h.nguyen | tags=audit,backup,onboarding
T-09129 | 2027-03-11T18:42:18+09:00 | region=APAC | sev=4 | status=updated | owner=k.tanaka | tags=licence,password
T-01478 | 2027-03-10T23:51:53-04:00 | region=US-East | sev=2 | status=updated | owner=d.carter | tags=mobile,network
T-04592 | 2027-03-09T16:10:35+01:00 | region=EU-West | sev=2 | status=closed | owner=m.okafor | tags=legal-hold
T-09035 | 2027-03-09T19:50:16+01:00 | region=EU-North | sev=2 | status=opened | owner=a.nowak | tags=email,outage
T-05605 | 2027-03-09T14:41:00-05:00 | region=US-East | sev=3 | status=updated | owner=d.carter | tags=audit,onboarding,vpn
T-05322 | 2027-03-10T02:08:35+02:00 | region=EU-North | sev=1 | status=reopened | owner=l.berg | tags=email,outage
T-05605 | 2027-03-09T20:36:00-05:00 | region=US-East | sev=4 | status=closed | owner=d.carter | tags=audit,onboarding,vpn
T-09035 | 2027-03-10T03:45:16+02:00 | region=EU-North | sev=2 | status=updated | owner=e.holm | tags=email,outage
T-04554 | 2027-03-10T04:09:28+02:00 | region=EU-North | sev=2 | status=updated | owner=j.li | tags=vpn
T-04520 | 2027-03-09T21:21:34-07:00 | region=US-West | sev=4 | status=opened | owner=r.young | tags=wifi
T-05392 | 2027-03-10T06:56:30+01:00 | region=EU-North | sev=2 | status=updated | owner=t.virtanen | tags=mobile,onboarding
T-05466 | 2027-03-09T22:00:11-08:00 | region=US-West | sev=3 | status=opened | owner=r.young | tags=access,legal_hold
T-04520 | 2027-03-10T00:02:34-07:00 | region=US-West | sev=3 | status=updated | owner=t.riviera | tags=wifi
T-09129 | 2027-03-10T14:15:18+05:30 | region=APAC | sev=1 | status=opened | owner=s.iyer | tags=licence,password
T-05882 | 2027-03-10T18:00:56+09:00 | region=APAC | sev=2 | status=closed | owner=p.wong | tags=access,network
T-02333 | 2027-03-10T10:11:53+00:00 | region=EU-West | sev=4 | status=opened | owner=s.murphy | tags=backup,password,printer
T-04520 | 2027-03-10T06:18:34-07:00 | region=US-West | sev=4 | status=updated | owner=t.riviera | tags=wifi
T-08412 | 2027-03-10T14:35:12+01:00 | region=EU-North | sev=3 | status=opened | owner=t.virtanen | tags=access,mobile
T-09876 | 2027-03-10T23:56:19+09:00 | region=APAC | sev=3 | status=updated | owner=s.iyer | tags=onboarding
T-08494 | 2027-03-10T23:30:58+08:00 | region=APAC | sev=3 | status=closed | owner=r.sato | tags=licence,network
T-01478 | 2027-03-10T19:56:53-04:00 | region=US-East | sev=1 | status=opened | owner=t.rivera | tags=mobile,network
T-09876 | 2027-03-11T13:10:19+05:30 | region=APAC | sev=2 | status=updated | owner=j.lee | tags=onboarding
T-05343 | 2027-03-11T09:38:15+01:00 | region=EU-North | sev=1 | status=opened | owner=j.li | tags=backup,onboarding
T-01044 | 2027-03-12T19:27:58-08:00 | region=US-West | sev=4 | status=closed | owner=g.chen | tags=wifi
T-05746 | 2027-03-11T10:41:26+00:00 | region=EU-West | sev=2 | status=opened | owner=m.okafor | tags=backup,licence
T-02901 | 2027-03-13T06:27:54+00:00 | region=EU-West | sev=3 | status=opened | owner=m.okafor | tags=mobile,network
T-09129 | 2027-03-11T21:29:18+08:00 | region=APAC | sev=1 | status=updated | owner=k.tanaka | tags=licence,password
T-04520 | 2027-03-11T05:58:34-08:00 | region=US-West | sev=1 | status=updated | owner=g.chan | tags=wifi
T-01044 | 2027-03-12T15:51:58-07:00 | region=US-West | sev=1 | status=updated | owner=t.riviera | tags=wifi
T-02333 | 2027-03-11T04:05:53+01:00 | region=EU-West | sev=3 | status=updated | owner=r.costa | tags=backup,password,printer
T-02955 | 2027-03-11T14:25:47-05:00 | region=US-East | sev=3 | status=closed | owner=t.rivera | tags=audit,legal-holds
T-02333 | 2027-03-11T21:23:53+01:00 | region=EU-West | sev=2 | status=updated | owner=c.dubois | tags=backup,password,printer
T-04554 | 2027-03-11T22:50:28+01:00 | region=EU-North | sev=2 | status=closed | owner=j.li | tags=vpn
T-08494 | 2027-03-12T07:21:58+09:00 | region=APAC | sev=2 | status=reopened | owner=j.lee | tags=licence,network
T-03044 | 2027-03-11T15:59:35-07:00 | region=US-West | sev=1 | status=opened | owner=f.ortiz | tags=network,printer
T-09876 | 2027-03-12T08:41:19+09:00 | region=APAC | sev=3 | status=updated | owner=k.tanaka | tags=onboarding
T-07659 | 2027-03-12T09:41:00+09:00 | region=APAC | sev=4 | status=opened | owner=d.kim | tags=outage,password
T-05392 | 2027-03-12T02:32:30+01:00 | region=EU-North | sev=2 | status=closed | owner=m.jensen | tags=mobile,onboarding
T-01478 | 2027-03-12T00:28:53-04:00 | region=US-East | sev=3 | status=updated | owner=n.patel | tags=mobile,network
T-03044 | 2027-03-11T23:57:35-08:00 | region=US-West | sev=4 | status=updated | owner=e.stone | tags=network,printer
T-01272 | 2027-03-12T13:30:20+05:30 | region=APAC | sev=1 | status=opened | owner=k.tanaka | tags=vpn,wifi
T-02837 | 2027-03-12T03:00:32-05:00 | region=US-East | sev=1 | status=opened | owner=w.grant | tags=licence,outage,password
T-04603 | 2027-03-12T08:00:33+00:00 | region=EU-West | sev=1 | status=opened | owner=c.dubois | tags=outage,vpn
T-04863 | 2027-03-12T14:00:27+05:30 | region=APAC | sev=1 | status=opened | owner=d.kim | tags=audit,wifi
T-07057 | 2027-03-12T09:30:46+01:00 | region=EU-West | sev=1 | status=opened | owner=m.okafor | tags=hardware
T-01478 | 2027-03-12T04:44:53-04:00 | region=US-East | sev=4 | status=updated | owner=b.hughes | tags=mobile,network
T-04717 | 2027-03-12T14:30:18+05:30 | region=APAC | sev=1 | status=opened | owner=p.wong | tags=wifi
T-09351 | 2027-03-12T05:00:25-04:00 | region=US-East | sev=2 | status=opened | owner=w.grant | tags=mobile,network,outage
T-05882 | 2027-03-12T17:00:34+08:00 | region=APAC | sev=1 | status=reopened | owner=s.iyer | tags=access,network
T-01194 | 2027-03-12T09:00:45+00:00 | region=EU-West | sev=3 | status=opened | owner=l.moreau | tags=printer,wifi
T-05325 | 2027-03-12T04:00:50-05:00 | region=US-East | sev=2 | status=opened | owner=t.rivera | tags=vpn,wifi
T-02766 | 2027-03-12T10:00:54+01:00 | region=EU-North | sev=2 | status=opened | owner=t.virtanen | tags=email,mobile
T-03850 | 2027-03-12T18:43:20+09:00 | region=APAC | sev=1 | status=opened | owner=r.sato | tags=access,email
T-04550 | 2027-03-12T02:31:44-08:00 | region=US-West | sev=3 | status=opened | owner=e.stone | tags=licence,printer
T-08412 | 2027-03-12T13:47:12+02:00 | region=EU-North | sev=1 | status=closed | owner=e.holm | tags=access,mobile
T-04520 | 2027-03-12T04:25:34-08:00 | region=US-West | sev=2 | status=updated | owner=e.stone | tags=wifi
T-06625 | 2027-03-12T15:53:35+02:00 | region=EU-North | sev=3 | status=opened | owner=j.li | tags=hardware,password
T-01749 | 2027-03-13T01:14:18+09:00 | region=APAC | sev=1 | status=opened | owner=j.lee | tags=access,onboarding
T-02333 | 2027-03-12T16:22:53+00:00 | region=EU-West | sev=1 | status=updated | owner=c.dubois | tags=backup,password,printer
T-01044 | 2027-03-12T09:36:58-07:00 | region=US-West | sev=1 | status=opened | owner=t.riviera | tags=wifi
T-03561 | 2027-03-12T13:07:42-04:00 | region=US-East | sev=3 | status=opened | owner=b.hughes | tags=backup,network,printer
T-03850 | 2027-03-12T23:56:20+05:30 | region=APAC | sev=3 | status=updated | owner=k.tanaka | tags=access,email
T-09035 | 2027-03-12T19:48:16+01:00 | region=EU-North | sev=1 | status=closed | owner=e.holm | tags=email,outage
T-03163 | 2027-03-12T23:42:50+02:00 | region=EU-North | sev=4 | status=opened | owner=t.virtanen | tags=email,network
T-04550 | 2027-03-12T13:57:44-08:00 | region=US-West | sev=1 | status=updated | owner=g.chen | tags=licence,printer
T-05466 | 2027-03-12T14:10:06-08:00 | region=US-West | sev=2 | status=closed | owner=g.chan | tags=access,legal_hold
T-03044 | 2027-03-12T14:58:35-08:00 | region=US-West | sev=2 | status=updated | owner=g.chen | tags=network,printer
T-06625 | 2027-03-13T01:19:35+01:00 | region=EU-North | sev=4 | status=updated | owner=e.holm | tags=hardware,password
T-01044 | 2027-03-12T17:19:58-07:00 | region=US-West | sev=4 | status=updated | owner=g.chan | tags=wifi
T-01478 | 2027-03-13T05:26:53-04:00 | region=US-East | sev=2 | status=closed | owner=b.hughes | tags=mobile,network
T-03163 | 2027-03-13T05:04:50+02:00 | region=EU-North | sev=4 | status=updated | owner=j.li | tags=email,network
T-06357 | 2027-03-12T22:15:12-05:00 | region=US-East | sev=1 | status=opened | owner=t.rivera | tags=onboarding,outage
T-01478 | 2027-03-12T22:23:53-05:00 | region=US-East | sev=3 | status=updated | owner=m.okoye | tags=mobile,network
T-03044 | 2027-03-12T20:44:35-07:00 | region=US-West | sev=4 | status=closed | owner=e.stone | tags=network,printer
T-02825 | 2027-03-13T12:45:16+08:00 | region=APAC | sev=1 | status=opened | owner=p.wong | tags=outage,vpn
T-09129 | 2027-03-15T13:08:18+08:00 | region=APAC | sev=4 | status=closed | owner=j.lee | tags=licence,password
T-08918 | 2027-03-13T14:10:23+09:00 | region=APAC | sev=2 | status=opened | owner=p.wong | tags=hardware
T-01000 | 2027-03-13T09:00:01+02:00 | region=EU-North | sev=1 | status=opened | owner=o.larsen | tags=vpn
T-06319 | 2027-03-13T03:00:02-04:00 | region=US-East | sev=1 | status=opened | owner=w.grant | tags=backup,onboarding,password
T-05395 | 2027-03-13T08:00:04+01:00 | region=EU-North | sev=1 | status=opened | owner=o.larsen | tags=access,printer,vpn
T-07617 | 2027-03-13T07:00:11+00:00 | region=EU-West | sev=1 | status=opened | owner=p.silva | tags=wifi
T-09596 | 2027-03-13T02:00:12-05:00 | region=US-East | sev=2 | status=opened | owner=w.grant | tags=email,outage
T-02438 | 2027-03-13T09:00:24+02:00 | region=EU-North | sev=1 | status=opened | owner=t.virtanen | tags=audit
T-09785 | 2027-03-13T16:00:31+09:00 | region=APAC | sev=1 | status=opened | owner=k.tanaka | tags=access,onboarding
T-06924 | 2027-03-13T08:00:53+01:00 | region=EU-West | sev=1 | status=opened | owner=p.silva | tags=network,password
T-01723 | 2027-03-13T00:00:56-07:00 | region=US-West | sev=1 | status=opened | owner=e.stone | tags=email,network
T-07019 | 2027-03-13T08:00:56+01:00 | region=EU-North | sev=1 | status=opened | owner=o.larsen | tags=access,licence,vpn
T-02901 | 2027-03-13T08:46:54+00:00 | region=EU-West | sev=3 | status=updated | owner=r.costa | tags=mobile,network
T-03330 | 2027-03-13T02:32:04-07:00 | region=US-West | sev=1 | status=opened | owner=f.ortiz | tags=audit,network
T-02333 | 2027-03-13T10:55:53+00:00 | region=EU-West | sev=2 | status=updated | owner=a.novak | tags=backup,password,printer
T-07659 | 2027-03-13T20:48:00+09:00 | region=APAC | sev=1 | status=closed | owner=k.tanaka | tags=outage,password
T-07057 | 2027-03-13T13:00:06+01:00 | region=EU-West | sev=2 | status=updated | owner=c.dubois | tags=hardware
T-04863 | 2027-03-13T17:30:39+05:30 | region=APAC | sev=3 | status=updated | owner=s.iyer | tags=audit,wifi
T-06625 | 2027-03-13T16:39:35+02:00 | region=EU-North | sev=2 | status=updated | owner=e.holm | tags=hardware,password
T-03330 | 2027-03-13T06:46:04-08:00 | region=US-West | sev=4 | status=updated | owner=r.young | tags=audit,network
T-08826 | 2027-03-13T20:43:57+05:30 | region=APAC | sev=2 | status=opened | owner=r.sato | tags=backup,onboarding
T-02901 | 2027-03-13T16:01:54+00:00 | region=EU-West | sev=3 | status=updated | owner=m.okafor | tags=mobile,network
T-08494 | 2027-03-13T21:52:58+05:30 | region=APAC | sev=1 | status=closed | owner=s.iyer | tags=licence,network
T-03163 | 2027-03-13T19:37:50+02:00 | region=EU-North | sev=2 | status=updated | owner=e.holm | tags=email,network
T-06985 | 2027-03-13T18:45:47+01:00 | region=EU-West | sev=4 | status=opened | owner=l.moreau | tags=licence,printer
T-03782 | 2027-03-13T12:00:59-08:00 | region=US-West | sev=2 | status=opened | owner=g.chan | tags=audit,email,password
T-03850 | 2027-03-14T01:46:20+05:30 | region=APAC | sev=2 | status=closed | owner=h.nguyen | tags=access,email
T-05265 | 2027-03-13T20:44:32+00:00 | region=EU-West | sev=2 | status=opened | owner=m.okafor | tags=printer,wifi
T-02582 | 2027-03-13T23:39:00+08:00 | region=APAC | sev=4 | status=opened | owner=r.sato | tags=email,mobile,network
T-03330 | 2027-03-13T15:42:04-07:00 | region=US-West | sev=1 | status=updated | owner=e.stone | tags=audit,network
T-01272 | 2027-03-13T23:20:17+00:00 | region=APAC | sev=1 | status=closed | owner=j.lee | tags=vpn,wifi
T-04603 | 2027-03-13T23:50:08+00:00 | region=EU-West | sev=1 | status=closed | owner=l.moreau | tags=outage,vpn
T-04079 | 2027-03-13T19:32:29-05:00 | region=US-East | sev=2 | status=opened | owner=n.patel | tags=mobile
T-02414 | 2027-03-14T08:44:59+08:00 | region=APAC | sev=2 | status=opened | owner=h.nguyen | tags=email,hardware
T-08826 | 2027-03-14T09:36:57+08:00 | region=APAC | sev=1 | status=updated | owner=d.kim | tags=backup,onboarding
T-02582 | 2027-03-14T07:25:00+05:30 | region=APAC | sev=1 | status=updated | owner=s.iyer | tags=email,mobile,network
T-01845 | 2027-03-14T11:32:15+09:00 | region=APAC | sev=2 | status=opened | owner=d.kim | tags=access,password
T-08603 | 2027-03-13T20:30:57-07:00 | region=US-West | sev=1 | status=opened | owner=f.ortiz | tags=hardware,wifi
T-06357 | 2027-03-14T00:17:12-04:00 | region=US-East | sev=1 | status=updated | owner=m.okoye | tags=onboarding,outage
T-04520 | 2027-03-11T23:17:34-07:00 | region=US-West | sev=4 | status=closed | owner=g.chen | tags=wifi
T-04079 | 2027-03-14T04:10:29-04:00 | region=US-East | sev=4 | status=updated | owner=t.rivera | tags=mobile
T-04081 | 2027-03-14T03:13:08-05:00 | region=US-East | sev=3 | status=opened | owner=w.grant | tags=backup
T-02830 | 2027-03-14T14:30:51+05:30 | region=APAC | sev=1 | status=opened | owner=r.sato | tags=outage,password
T-02519 | 2027-03-14T05:00:56-04:00 | region=US-East | sev=1 | status=opened | owner=k.brooks | tags=email,password
T-01000 | 2027-03-14T10:10:57+01:00 | region=EU-North | sev=1 | status=closed | owner=m.jensen | tags=vpn
T-09129 | 2027-03-15T00:24:18+09:00 | region=APAC | sev=2 | status=reopened | owner=s.iyer | tags=licence,password
T-07617 | 2027-03-14T10:15:02+00:00 | region=EU-West | sev=1 | status=closed | owner=p.silva | tags=wifi
T-01749 | 2027-03-14T19:18:00+09:00 | region=APAC | sev=1 | status=closed | owner=s.iyer | tags=access,onboarding
T-02106 | 2027-03-14T02:30:24-08:00 | region=US-West | sev=1 | status=closed | owner=g.chen | tags=access,wifi
T-06985 | 2027-03-14T10:39:47+00:00 | region=EU-West | sev=1 | status=updated | owner=m.okafor | tags=licence,printer
T-07019 | 2027-03-14T12:11:16+01:00 | region=EU-North | sev=2 | status=closed | owner=m.jensen | tags=access,licence,vpn
T-05343 | 2027-03-14T12:11:52+01:00 | region=EU-North | sev=1 | status=closed | owner=m.jensen | tags=backup,onboarding
T-01000 | 2027-03-14T13:20:06+02:00 | region=EU-North | sev=1 | status=reopened | owner=m.jensen | tags=vpn
T-05325 | 2027-03-14T06:25:08-05:00 | region=US-East | sev=1 | status=closed | owner=m.okoye | tags=vpn,wifi
T-02766 | 2027-03-14T12:25:19+01:00 | region=EU-North | sev=1 | status=closed | owner=m.jensen | tags=email,mobile
T-02438 | 2027-03-14T13:00:31+01:00 | region=EU-North | sev=1 | status=reopened | owner=j.li | tags=audit
T-05395 | 2027-03-14T13:07:53+01:00 | region=EU-North | sev=3 | status=closed | owner=m.jensen | tags=access,printer,vpn
T-01723 | 2027-03-14T04:32:33-08:00 | region=US-West | sev=3 | status=closed | owner=r.young | tags=email,network
T-04863 | 2027-03-14T21:40:03+09:00 | region=APAC | sev=3 | status=closed | owner=p.wong | tags=audit,wifi
T-07057 | 2027-03-14T12:40:51+00:00 | region=EU-West | sev=2 | status=closed | owner=l.moreau | tags=hardware
T-06319 | 2027-03-14T07:41:33-05:00 | region=US-East | sev=3 | status=closed | owner=m.okoye | tags=backup,onboarding,password
T-09129 | 2027-03-13T17:44:18+08:00 | region=APAC | sev=2 | status=closed | owner=s.iyer | tags=licence,password
T-02582 | 2027-03-15T02:25:00+05:30 | region=APAC | sev=3 | status=updated | owner=s.iyer | tags=email,mobile,network
T-05882 | 2027-03-14T22:00:35+09:00 | region=APAC | sev=1 | status=closed | owner=s.iyer | tags=access,network
T-02519 | 2027-03-14T08:00:47-05:00 | region=US-East | sev=1 | status=updated | owner=m.okoye | tags=email,password
T-02830 | 2027-03-14T22:00:47+09:00 | region=APAC | sev=1 | status=updated | owner=k.tanaka | tags=outage,password
T-03163 | 2027-03-15T02:03:50+01:00 | region=EU-North | sev=4 | status=closed | owner=m.jensen | tags=email,network
T-07986 | 2027-03-14T14:09:11+01:00 | region=EU-West | sev=4 | status=opened | owner=a.novak | tags=backup
T-01194 | 2027-03-14T14:10:22+01:00 | region=EU-West | sev=1 | status=closed | owner=l.moreau | tags=printer,wifi
T-04717 | 2027-03-14T18:44:34+05:30 | region=APAC | sev=1 | status=closed | owner=s.iyer | tags=wifi
T-03561 | 2027-03-14T08:24:48-05:00 | region=US-East | sev=1 | status=closed | owner=m.okoye | tags=backup,network,printer
T-06357 | 2027-03-13T11:34:12-05:00 | region=US-East | sev=4 | status=updated | owner=b.hughes | tags=onboarding,outage
T-09351 | 2027-03-14T08:35:47-05:00 | region=US-East | sev=1 | status=closed | owner=t.rivera | tags=mobile,network,outage
T-05265 | 2027-03-14T14:58:32+01:00 | region=EU-West | sev=2 | status=updated | owner=r.costa | tags=printer,wifi
T-06924 | 2027-03-14T14:59:37+01:00 | region=EU-West | sev=4 | status=closed | owner=p.silva | tags=network,password
T-09596 | 2027-03-14T09:00:07-05:00 | region=US-East | sev=1 | status=closed | owner=b.hughes | tags=email,outage
T-09785 | 2027-03-14T23:12:00+09:00 | region=APAC | sev=2 | status=closed | owner=s.iyer | tags=access,onboarding
T-05746 | 2027-03-14T15:16:34+01:00 | region=EU-West | sev=1 | status=closed | owner=m.okafor | tags=backup,licence
T-01000 | 2027-03-14T16:30:02+01:00 | region=EU-North | sev=2 | status=closed | owner=m.jensen | tags=vpn
T-03188 | 2027-03-14T07:40:25-08:00 | region=US-West | sev=1 | status=opened | owner=g.chan | tags=network,onboarding,wifi
T-02438 | 2027-03-14T18:00:02+02:00 | region=EU-North | sev=1 | status=closed | owner=t.virtanen | tags=audit
T-09596 | 2027-03-14T12:00:58-04:00 | region=US-East | sev=1 | status=reopened | owner=d.carter | tags=email,outage
T-02106 | 2027-03-12T00:00:28-07:00 | region=US-West | sev=1 | status=opened | owner=l.fisher | tags=access,wifi
T-07490 | 2027-03-14T18:10:27+01:00 | region=EU-West | sev=1 | status=opened | owner=s.murphy | tags=backup,licence,password
T-02438 | 2027-03-14T09:00:54+01:00 | region=EU-North | sev=2 | status=closed | owner=m.jensen | tags=audit
T-02825 | 2027-03-15T02:30:43+08:00 | region=APAC | sev=1 | status=closed | owner=p.wong | tags=outage,vpn
T-08918 | 2027-03-15T04:10:10+09:00 | region=APAC | sev=1 | status=closed | owner=s.iyer | tags=hardware
T-09596 | 2027-03-14T15:00:20-05:00 | region=US-East | sev=1 | status=closed | owner=b.hughes | tags=email,outage
T-01044 | 2027-03-13T11:04:58-08:00 | region=US-West | sev=4 | status=reopened | owner=l.fisher | tags=wifi
T-06985 | 2027-03-14T22:13:47+01:00 | region=EU-West | sev=4 | status=updated | owner=l.moreau | tags=licence,printer
T-02837 | 2027-03-15T00:10:30+00:00 | region=US-East | sev=1 | status=closed | owner=m.okoye | tags=licence,outage,password
T-06625 | 2027-03-15T02:04:35+01:00 | region=EU-North | sev=3 | status=closed | owner=t.virtanen | tags=hardware,password
T-04717 | 2027-03-15T10:10:14+09:00 | region=APAC | sev=1 | status=updated | owner=p.wong | tags=wifi
T-01845 | 2027-03-15T07:05:15+05:30 | region=APAC | sev=4 | status=updated | owner=k.tanaka | tags=access,password
T-04550 | 2027-03-14T17:49:44-08:00 | region=US-West | sev=3 | status=closed | owner=t.riviera | tags=licence,printer
T-02582 | 2027-03-15T08:35:00+05:30 | region=APAC | sev=3 | status=closed | owner=p.wong | tags=email,mobile,network
T-02901 | 2027-03-15T04:13:54+01:00 | region=EU-West | sev=2 | status=closed | owner=p.silva | tags=mobile,network
T-03782 | 2027-03-14T19:20:16-08:00 | region=US-West | sev=1 | status=closed | owner=g.chen | tags=audit,email,password
T-01038 | 2027-03-15T08:59:26+05:30 | region=APAC | sev=4 | status=opened | owner=j.lee | tags=mobile,vpn
T-09581 | 2027-03-15T05:08:53+01:00 | region=EU-North | sev=3 | status=opened | owner=e.holm | tags=outage,wifi
T-08603 | 2027-03-14T22:05:42-07:00 | region=US-West | sev=1 | status=closed | owner=g.chan | tags=hardware,wifi
T-07986 | 2027-03-15T05:55:11+00:00 | region=EU-West | sev=2 | status=updated | owner=m.okafor | tags=backup
T-03758 | 2027-03-15T00:07:13-07:00 | region=US-West | sev=2 | status=opened | owner=g.chen | tags=email,vpn
T-01194 | 2027-03-15T08:55:36+01:00 | region=EU-West | sev=3 | status=updated | owner=p.silva | tags=printer,wifi
T-07617 | 2027-03-15T09:00:30+01:00 | region=EU-West | sev=1 | status=reopened | owner=c.dubois | tags=wifi
T-04081 | 2027-03-15T03:09:08-05:00 | region=US-East | sev=4 | status=closed | owner=n.patel | tags=backup
T-09351 | 2027-03-15T03:33:03-05:00 | region=US-East | sev=2 | status=updated | owner=k.brooks | tags=mobile,network,outage
T-02766 | 2027-03-15T11:15:22+02:00 | region=EU-North | sev=2 | status=reopened | owner=t.virtanen | tags=email,mobile
T-07545 | 2027-03-15T04:46:33-07:00 | region=US-West | sev=3 | status=opened | owner=g.chen | tags=password
T-08826 | 2027-03-15T19:25:57+05:30 | region=APAC | sev=1 | status=closed | owner=d.kim | tags=backup,onboarding
T-07490 | 2027-03-15T14:59:27+01:00 | region=EU-West | sev=1 | status=closed | owner=s.murphy | tags=backup,licence,password
T-08526 | 2027-03-15T23:12:57+09:00 | region=APAC | sev=4 | status=opened | owner=k.tanaka | tags=password
T-09581 | 2027-03-15T16:36:53+02:00 | region=EU-North | sev=3 | status=closed | owner=o.larsen | tags=outage,wifi
T-04081 | 2027-03-15T12:25:08-05:00 | region=US-East | sev=4 | status=reopened | owner=t.rivera | tags=backup
T-03758 | 2027-03-15T09:28:13-08:00 | region=US-West | sev=1 | status=updated | owner=e.stone | tags=email,vpn
T-02414 | 2027-03-16T04:09:59+09:00 | region=APAC | sev=4 | status=closed | owner=r.sato | tags=email,hardware
T-02333 | 2027-03-15T21:36:53+01:00 | region=EU-West | sev=4 | status=closed | owner=l.moreau | tags=backup,password,printer
T-01845 | 2027-03-15T11:52:15+05:30 | region=APAC | sev=1 | status=updated | owner=k.tanaka | tags=access,password
T-03330 | 2027-03-15T16:47:04-07:00 | region=US-West | sev=3 | status=closed | owner=f.ortiz | tags=audit,network
T-06985 | 2027-03-16T03:48:47+01:00 | region=EU-West | sev=4 | status=closed | owner=c.dubois | tags=licence,printer
T-03758 | 2027-03-15T19:28:13-08:00 | region=US-West | sev=2 | status=updated | owner=g.chen | tags=email,vpn
T-02391 | 2027-03-15T22:32:50-05:00 | region=US-East | sev=2 | status=opened | owner=b.hughes | tags=email,licence,printer
T-07986 | 2027-03-16T05:38:11+01:00 | region=EU-West | sev=2 | status=updated | owner=r.costa | tags=backup
T-08526 | 2027-03-16T13:16:57+08:00 | region=APAC | sev=3 | status=updated | owner=h.nguyen | tags=password
T-03630 | 2027-03-16T13:38:29+08:00 | region=APAC | sev=4 | status=opened | owner=p.wong | tags=email,onboarding
T-01845 | 2027-03-16T15:00:15+08:00 | region=APAC | sev=4 | status=updated | owner=j.lee | tags=access,password
T-08274 | 2027-03-16T09:01:34+01:00 | region=EU-North | sev=4 | status=opened | owner=e.holm | tags=password
T-03918 | 2027-03-16T03:44:46-05:00 | region=US-East | sev=1 | status=opened | owner=n.patel | tags=backup,hardware
T-05325 | 2027-03-16T04:15:15-05:00 | region=US-East | sev=2 | status=reopened | owner=n.patel | tags=vpn,wifi
T-03918 | 2027-03-16T06:02:46-04:00 | region=US-East | sev=2 | status=updated | owner=m.okoye | tags=backup,hardware
T-07545 | 2027-03-16T02:38:33-08:00 | region=US-West | sev=4 | status=updated | owner=f.ortiz | tags=password
T-05265 | 2027-03-16T11:48:32+01:00 | region=EU-West | sev=1 | status=closed | owner=c.dubois | tags=printer,wifi
T-01845 | 2027-03-17T10:57:15+08:00 | region=APAC | sev=3 | status=updated | owner=j.lee | tags=access,password
T-02391 | 2027-03-16T10:03:50-04:00 | region=US-East | sev=4 | status=updated | owner=m.okoye | tags=email,licence,printer
T-03163 | 2027-03-16T15:12:50+01:00 | region=EU-North | sev=2 | status=reopened | owner=o.larsen | tags=email,network
T-07986 | 2027-03-17T03:58:11+01:00 | region=EU-West | sev=2 | status=updated | owner=c.dubois | tags=backup
T-06625 | 2027-03-16T17:13:35+02:00 | region=EU-North | sev=4 | status=reopened | owner=m.jensen | tags=hardware,password
T-03188 | 2027-03-16T10:06:25-07:00 | region=US-West | sev=4 | status=closed | owner=l.fisher | tags=network,onboarding,wifi
T-07850 | 2027-03-16T18:54:55+01:00 | region=EU-North | sev=2 | status=closed | owner=o.larsen | tags=password,wifi
T-04079 | 2027-03-16T18:18:29-04:00 | region=US-East | sev=2 | status=closed | owner=w.grant | tags=mobile
T-03758 | 2027-03-16T15:50:13-07:00 | region=US-West | sev=3 | status=closed | owner=g.chan | tags=email,vpn
T-07850 | 2027-03-16T11:38:55+01:00 | region=EU-North | sev=2 | status=opened | owner=m.jensen | tags=password,wifi
T-01038 | 2027-03-17T07:53:26+05:30 | region=APAC | sev=4 | status=closed | owner=k.tanaka | tags=mobile,vpn
T-07986 | 2027-03-16T16:28:11+01:00 | region=EU-West | sev=2 | status=updated | owner=p.silva | tags=backup
T-08274 | 2027-03-17T04:49:34+02:00 | region=EU-North | sev=4 | status=updated | owner=t.virtanen | tags=password
T-04461 | 2027-03-17T09:02:48+05:30 | region=APAC | sev=1 | status=opened | owner=s.iyer | tags=mobile,onboarding
T-02391 | 2027-03-17T00:05:50-04:00 | region=US-East | sev=4 | status=updated | owner=t.rivera | tags=email,licence,printer
T-01533 | 2027-03-17T10:36:35+02:00 | region=EU-North | sev=3 | status=opened | owner=j.li | tags=hardware
T-04778 | 2027-03-17T09:51:21+01:00 | region=EU-West | sev=2 | status=opened | owner=r.costa | tags=mobile,outage,wifi
T-07617 | 2027-03-17T10:00:09+01:00 | region=EU-West | sev=1 | status=closed | owner=m.okafor | tags=wifi
T-04778 | 2027-03-17T12:21:21+01:00 | region=EU-West | sev=4 | status=updated | owner=c.dubois | tags=mobile,outage,wifi
T-08274 | 2027-03-17T14:43:34+02:00 | region=EU-North | sev=2 | status=closed | owner=a.nowak | tags=password
T-04461 | 2027-03-17T20:01:48+05:30 | region=APAC | sev=1 | status=updated | owner=h.nguyen | tags=mobile,onboarding
T-01533 | 2027-03-17T17:26:35+02:00 | region=EU-North | sev=3 | status=updated | owner=m.jensen | tags=hardware
T-01533 | 2027-03-17T21:19:35+02:00 | region=EU-North | sev=1 | status=updated | owner=o.larsen | tags=hardware
T-04461 | 2027-03-18T05:10:48+08:00 | region=APAC | sev=2 | status=closed | owner=r.sato | tags=mobile,onboarding
T-03188 | 2027-03-17T16:42:25-07:00 | region=US-West | sev=1 | status=reopened | owner=e.stone | tags=network,onboarding,wifi
T-06625 | 2027-03-18T02:36:35+02:00 | region=EU-North | sev=1 | status=closed | owner=t.virtanen | tags=hardware,password
T-03630 | 2027-03-18T09:07:29+08:00 | region=APAC | sev=4 | status=closed | owner=h.nguyen | tags=email,onboarding
T-07925 | 2027-03-19T22:29:51+00:00 | region=EU-West | sev=3 | status=updated | owner=m.okafor | tags=audit
T-07925 | 2027-03-19T10:00:51+01:00 | region=EU-West | sev=3 | status=opened | owner=l.moreau | tags=audit
T-07545 | 2027-03-17T22:24:33-08:00 | region=US-West | sev=4 | status=closed | owner=e.stone | tags=password
T-08526 | 2027-03-18T15:28:57+09:00 | region=APAC | sev=4 | status=closed | owner=d.kim | tags=password
T-07986 | 2027-03-18T10:25:11+01:00 | region=EU-West | sev=4 | status=closed | owner=p.silva | tags=backup
T-06390 | 2027-03-18T20:05:13+09:00 | region=APAC | sev=4 | status=opened | owner=s.iyer | tags=password
T-04778 | 2027-03-18T11:41:21+00:00 | region=EU-West | sev=3 | status=closed | owner=a.novak | tags=mobile,outage,wifi
T-01533 | 2027-03-18T16:01:35+02:00 | region=EU-North | sev=2 | status=updated | owner=l.berg | tags=hardware
T-03918 | 2027-03-18T12:12:46-05:00 | region=US-East | sev=2 | status=closed | owner=n.patel | tags=backup,hardware
T-06390 | 2027-03-19T04:30:13+09:00 | region=APAC | sev=1 | status=updated | owner=r.sato | tags=password
T-01845 | 2027-03-19T03:14:15+05:30 | region=APAC | sev=3 | status=closed | owner=j.lee | tags=access,password
T-03188 | 2027-03-18T18:15:25-07:00 | region=US-West | sev=1 | status=closed | owner=g.chen | tags=network,onboarding,wifi
T-02391 | 2027-03-18T21:50:50-04:00 | region=US-East | sev=2 | status=closed | owner=n.patel | tags=email,licence,printer
T-03163 | 2027-03-19T08:10:50+01:00 | region=EU-North | sev=2 | status=closed | owner=m.jensen | tags=email,network
T-07831 | 2027-03-19T07:13:15-04:00 | region=US-East | sev=4 | status=opened | owner=k.brooks | tags=hardware,outage,printer
T-01533 | 2027-03-19T13:19:35+01:00 | region=EU-North | sev=3 | status=closed | owner=j.li | tags=hardware
T-03926 | 2027-03-19T14:59:21-04:00 | region=US-East | sev=3 | status=opened | owner=d.carter | tags=backup
T-01845 | 2027-03-20T04:27:15+08:00 | region=APAC | sev=4 | status=reopened | owner=k.tanaka | tags=access,password
T-01533 | 2027-03-19T21:33:35+01:00 | region=EU-North | sev=1 | status=reopened | owner=t.virtanen | tags=hardware
T-07831 | 2027-03-19T17:56:15-05:00 | region=US-East | sev=1 | status=updated | owner=t.rivera | tags=hardware,outage,printer
T-03416 | 2027-03-19T19:13:44-05:00 | region=US-East | sev=1 | status=opened | owner=d.carter | tags=email
T-03926 | 2027-03-19T20:50:21-04:00 | region=US-East | sev=1 | status=updated | owner=w.grant | tags=backup
T-04449 | 2027-03-20T03:03:04+02:00 | region=EU-North | sev=3 | status=updated | owner=m.jensen | tags=email,password
T-01845 | 2027-03-20T10:56:15+08:00 | region=APAC | sev=2 | status=closed | owner=p.wong | tags=access,password
T-03416 | 2027-03-20T03:06:44-04:00 | region=US-East | sev=4 | status=updated | owner=t.rivera | tags=email
T-04449 | 2027-03-19T22:39:04+01:00 | region=EU-North | sev=1 | status=opened | owner=m.jensen | tags=email,password
T-03534 | 2027-03-20T11:07:44+01:00 | region=EU-West | sev=3 | status=opened | owner=p.silva | tags=onboarding,outage,vpn
T-04449 | 2027-03-20T11:41:04+01:00 | region=EU-North | sev=2 | status=updated | owner=l.berg | tags=email,password
T-03811 | 2027-03-20T16:20:49+02:00 | region=EU-North | sev=2 | status=opened | owner=o.larsen | tags=password
T-03926 | 2027-03-20T12:14:21-05:00 | region=US-East | sev=2 | status=closed | owner=m.okoye | tags=backup
T-04449 | 2027-03-21T08:07:04+02:00 | region=EU-North | sev=3 | status=updated | owner=t.virtanen | tags=email,password
T-03534 | 2027-03-21T09:46:44+01:00 | region=EU-West | sev=4 | status=updated | owner=s.murphy | tags=onboarding,outage,vpn
T-06390 | 2027-03-21T16:52:13+08:00 | region=APAC | sev=4 | status=closed | owner=d.kim | tags=password
T-04449 | 2027-03-21T10:41:04+01:00 | region=EU-North | sev=2 | status=closed | owner=t.virtanen | tags=email,password
T-06390 | 2027-03-21T20:19:13+09:00 | region=APAC | sev=2 | status=updated | owner=j.lee | tags=password
T-07831 | 2027-03-21T08:36:15-04:00 | region=US-East | sev=1 | status=closed | owner=d.carter | tags=hardware,outage,printer
T-03811 | 2027-03-21T18:20:49+02:00 | region=EU-North | sev=2 | status=closed | owner=a.nowak | tags=password
T-03534 | 2027-03-21T21:39:44+00:00 | region=EU-West | sev=4 | status=updated | owner=c.dubois | tags=onboarding,outage,vpn
T-03625 | 2027-03-22T12:43:25+01:00 | region=EU-West | sev=4 | status=opened | owner=l.moreau | tags=email,outage
T-03625 | 2027-03-22T16:07:25+00:00 | region=EU-West | sev=1 | status=closed | owner=s.murphy | tags=email,outage
T-02503 | 2027-03-22T11:08:12-07:00 | region=US-West | sev=4 | status=opened | owner=r.young | tags=backup,network,password
T-03416 | 2027-03-22T16:35:44-04:00 | region=US-East | sev=2 | status=closed | owner=k.brooks | tags=email
T-02512 | 2027-03-22T14:23:10-08:00 | region=US-West | sev=1 | status=opened | owner=e.stone | tags=mobile
T-09364 | 2027-03-23T02:51:53+02:00 | region=EU-North | sev=3 | status=updated | owner=j.li | tags=access,wifi
T-09515 | 2027-03-23T02:23:33-05:00 | region=US-East | sev=3 | status=opened | owner=k.brooks | tags=email,hardware
T-02512 | 2027-03-23T03:37:10-08:00 | region=US-West | sev=2 | status=updated | owner=g.chan | tags=mobile
T-09846 | 2027-03-23T21:01:46+09:00 | region=APAC | sev=2 | status=opened | owner=d.kim | tags=network,password,printer
T-02503 | 2027-03-23T05:25:12-08:00 | region=US-West | sev=3 | status=updated | owner=f.ortiz | tags=backup,network,password
T-09701 | 2027-03-23T10:35:58-04:00 | region=US-East | sev=4 | status=closed | owner=w.grant | tags=backup,onboarding,vpn
T-09846 | 2027-03-23T23:32:46+05:30 | region=APAC | sev=4 | status=updated | owner=d.kim | tags=network,password,printer
T-09701 | 2027-03-21T05:23:58-05:00 | region=US-East | sev=2 | status=opened | owner=n.patel | tags=backup,onboarding,vpn
T-02859 | 2027-03-23T19:23:50-05:00 | region=US-East | sev=4 | status=opened | owner=n.patel | tags=access,licence,vpn
T-09364 | 2027-03-22T09:40:53+02:00 | region=EU-North | sev=2 | status=opened | owner=o.larsen | tags=access,wifi
T-02503 | 2027-03-23T21:30:12-07:00 | region=US-West | sev=3 | status=updated | owner=e.stone | tags=backup,network,password
T-09602 | 2027-03-24T06:40:51+01:00 | region=EU-North | sev=1 | status=opened | owner=a.nowak | tags=licence
T-09515 | 2027-03-24T00:46:33-05:00 | region=US-East | sev=2 | status=updated | owner=b.hughes | tags=email,hardware
T-02859 | 2027-03-24T01:58:50-05:00 | region=US-East | sev=2 | status=updated | owner=d.carter | tags=access,licence,vpn
T-07701 | 2027-03-24T06:34:00-04:00 | region=US-East | sev=3 | status=opened | owner=b.hughes | tags=email,printer
T-09364 | 2027-03-24T08:57:53+02:00 | region=EU-North | sev=1 | status=closed | owner=m.jensen | tags=access,wifi
T-09602 | 2027-03-24T14:11:51+02:00 | region=EU-North | sev=2 | status=updated | owner=a.nowak | tags=licence
T-03534 | 2027-03-24T13:17:44+00:00 | region=EU-West | sev=2 | status=closed | owner=r.costa | tags=onboarding,outage,vpn
T-08153 | 2027-03-24T07:45:49-07:00 | region=US-West | sev=4 | status=opened | owner=f.ortiz | tags=email
T-09588 | 2027-03-24T21:12:36+01:00 | region=EU-North | sev=4 | status=opened | owner=m.jensen | tags=mobile
T-02512 | 2027-03-24T13:02:10-08:00 | region=US-West | sev=4 | status=closed | owner=t.riviera | tags=mobile
T-02859 | 2027-03-24T19:22:50-04:00 | region=US-East | sev=1 | status=updated | owner=m.okoye | tags=access,licence,vpn
T-08153 | 2027-03-24T15:53:49-08:00 | region=US-West | sev=4 | status=updated | owner=g.chan | tags=email
T-09588 | 2027-03-25T05:06:36+02:00 | region=EU-North | sev=4 | status=updated | owner=o.larsen | tags=mobile
T-06209 | 2027-03-26T12:28:04-08:00 | region=US-West | sev=1 | status=updated | owner=g.chan | tags=hardware,outage
T-09515 | 2027-03-25T00:42:33-05:00 | region=US-East | sev=3 | status=updated | owner=m.okoye | tags=email,hardware
T-07701 | 2027-03-25T02:42:00-05:00 | region=US-East | sev=1 | status=updated | owner=d.carter | tags=email,printer
T-09602 | 2027-03-25T09:05:51+01:00 | region=EU-North | sev=4 | status=updated | owner=a.nowak | tags=licence
T-05196 | 2027-03-25T04:47:12-04:00 | region=US-East | sev=3 | status=opened | owner=m.okoye | tags=backup,onboarding
T-09515 | 2027-03-25T09:36:33-04:00 | region=US-East | sev=1 | status=closed | owner=d.carter | tags=email,hardware
T-05196 | 2027-03-25T09:18:12-05:00 | region=US-East | sev=4 | status=updated | owner=k.brooks | tags=backup,onboarding
T-03219 | 2027-03-25T08:42:05-07:00 | region=US-West | sev=2 | status=opened | owner=l.fisher | tags=network,printer,wifi
T-08153 | 2027-03-25T09:21:49-08:00 | region=US-West | sev=1 | status=updated | owner=e.stone | tags=email
T-09588 | 2027-03-25T20:51:36+01:00 | region=EU-North | sev=4 | status=closed | owner=l.berg | tags=mobile
T-05196 | 2027-03-25T16:57:12-04:00 | region=US-East | sev=4 | status=updated | owner=k.brooks | tags=backup,onboarding
T-02859 | 2027-03-25T16:01:50-05:00 | region=US-East | sev=4 | status=updated | owner=k.brooks | tags=access,licence,vpn
T-03219 | 2027-03-25T13:33:05-08:00 | region=US-West | sev=2 | status=updated | owner=g.chan | tags=network,printer,wifi
T-09846 | 2027-03-26T05:39:46+08:00 | region=APAC | sev=2 | status=closed | owner=p.wong | tags=network,password,printer
T-08970 | 2027-03-25T14:11:30-08:00 | region=US-West | sev=4 | status=opened | owner=r.young | tags=audit
T-02503 | 2027-03-25T17:20:12-07:00 | region=US-West | sev=1 | status=closed | owner=g.chen | tags=backup,network,password
T-02503 | 2027-03-25T17:50:12-08:00 | region=US-West | sev=1 | status=updated | owner=r.young | tags=backup,network,password
T-07701 | 2027-03-25T21:14:00-05:00 | region=US-East | sev=4 | status=updated | owner=w.grant | tags=email,printer
T-01346 | 2027-03-25T20:16:37-07:00 | region=US-West | sev=3 | status=opened | owner=f.ortiz | tags=access,onboarding
T-05386 | 2027-03-26T05:58:37+01:00 | region=EU-West | sev=4 | status=opened | owner=c.dubois | tags=access
T-07872 | 2027-03-25T21:31:26-08:00 | region=US-West | sev=1 | status=opened | owner=e.stone | tags=mobile
T-07872 | 2027-03-26T02:38:26-07:00 | region=US-West | sev=1 | status=updated | owner=g.chen | tags=mobile
T-05386 | 2027-03-26T12:44:37+00:00 | region=EU-West | sev=1 | status=updated | owner=m.okafor | tags=access
T-07872 | 2027-03-26T06:30:26-08:00 | region=US-West | sev=4 | status=closed | owner=g.chan | tags=mobile
T-08970 | 2027-03-26T06:51:30-08:00 | region=US-West | sev=3 | status=updated | owner=f.ortiz | tags=audit
T-01517 | 2027-03-26T09:53:08-08:00 | region=US-West | sev=1 | status=opened | owner=f.ortiz | tags=access,email
T-03219 | 2027-03-26T09:58:05-08:00 | region=US-West | sev=2 | status=updated | owner=g.chen | tags=network,printer,wifi
T-06209 | 2027-03-26T11:07:04-07:00 | region=US-West | sev=1 | status=opened | owner=l.fisher | tags=hardware,outage
T-07872 | 2027-03-26T13:28:26-07:00 | region=US-West | sev=1 | status=updated | owner=t.riviera | tags=mobile
T-07643 | 2027-03-27T18:05:34+00:00 | region=EU-West | sev=2 | status=opened | owner=c.dubois | tags=access,printer,wifi
T-05196 | 2027-03-26T18:54:12-04:00 | region=US-East | sev=1 | status=closed | owner=w.grant | tags=backup,onboarding
T-01346 | 2027-03-26T16:28:37-07:00 | region=US-West | sev=2 | status=updated | owner=e.stone | tags=access,onboarding
T-08970 | 2027-03-26T15:41:30-08:00 | region=US-West | sev=3 | status=updated | owner=f.ortiz | tags=audit
T-08970 | 2027-03-27T19:47:30-08:00 | region=US-West | sev=1 | status=closed | owner=g.chan | tags=audit
T-01517 | 2027-03-26T22:57:08-07:00 | region=US-West | sev=4 | status=updated | owner=t.riviera | tags=access,email
T-08153 | 2027-03-27T01:21:49-08:00 | region=US-West | sev=2 | status=closed | owner=t.riviera | tags=email
T-06209 | 2027-03-27T02:31:04-07:00 | region=US-West | sev=3 | status=updated | owner=f.ortiz | tags=hardware,outage
T-05346 | 2027-03-27T03:21:10-08:00 | region=US-West | sev=1 | status=updated | owner=g.chen | tags=licence,outage
T-09602 | 2027-03-27T15:51:51+02:00 | region=EU-North | sev=4 | status=closed | owner=l.berg | tags=licence
T-03219 | 2027-03-27T07:16:05-08:00 | region=US-West | sev=3 | status=closed | owner=r.young | tags=network,printer,wifi
T-08970 | 2027-03-25T17:42:30-08:00 | region=US-West | sev=4 | status=updated | owner=t.riviera | tags=audit
T-08153 | 2027-03-27T11:50:49-07:00 | region=US-West | sev=4 | status=updated | owner=g.chen | tags=email
T-07643 | 2027-03-27T22:07:34+00:00 | region=EU-West | sev=2 | status=updated | owner=s.murphy | tags=access,printer,wifi
T-07643 | 2027-03-28T03:13:34+01:00 | region=EU-West | sev=3 | status=updated | owner=p.silva | tags=access,printer,wifi
T-02859 | 2027-03-26T05:44:50-04:00 | region=US-East | sev=4 | status=updated | owner=d.carter | tags=access,licence,vpn
T-07643 | 2027-03-28T07:43:34+00:00 | region=EU-West | sev=2 | status=updated | owner=s.murphy | tags=access,printer,wifi
T-05346 | 2027-03-26T07:44:10-08:00 | region=US-West | sev=1 | status=opened | owner=t.riviera | tags=licence,outage
T-01517 | 2027-03-28T13:14:08-07:00 | region=US-West | sev=3 | status=closed | owner=f.ortiz | tags=access,email
T-05346 | 2027-03-28T17:54:10-07:00 | region=US-West | sev=1 | status=closed | owner=g.chen | tags=licence,outage
T-05386 | 2027-03-29T04:39:37+00:00 | region=EU-West | sev=2 | status=closed | owner=r.costa | tags=access
T-05346 | 2027-03-29T05:52:10-07:00 | region=US-West | sev=1 | status=updated | owner=t.riviera | tags=licence,outage
T-08970 | 2027-03-29T06:04:30-07:00 | region=US-West | sev=1 | status=reopened | owner=l.fisher | tags=audit
T-01346 | 2027-03-29T05:37:37-08:00 | region=US-West | sev=4 | status=closed | owner=g.chen | tags=access,onboarding
T-07643 | 2027-03-30T04:47:34+01:00 | region=EU-West | sev=2 | status=closed | owner=m.okafor | tags=access,printer,wifi
T-01346 | 2027-03-30T04:44:37-07:00 | region=US-West | sev=3 | status=reopened | owner=e.stone | tags=access,onboarding
T-07643 | 2027-03-31T01:56:34+01:00 | region=EU-West | sev=1 | status=reopened | owner=s.murphy | tags=access,printer,wifi
T-06209 | 2027-03-29T15:21:04-07:00 | region=US-West | sev=4 | status=closed | owner=r.young | tags=hardware,outage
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

`ANSWERS["d2"]` is a string holding a JSON array of exactly 6 objects (standard JSON: double quotes, no comments, no text outside the array). Each object has exactly the keys `id`, `title`, `slug`, `words`, in that order. `id` and `words` are JSON integers. Letters means A-Z and a-z only. When two rules conflict, the higher-numbered rule wins.

1. The `id` values are distinct prime numbers between 100 and 200 inclusive, strictly increasing through the array.
2. Each `title` has exactly 3 words, made of letters only, separated by single spaces.
3. `slug` is the title in lower case with the spaces replaced by hyphens.
4. `words` is the number of words in the title.
5. No title contains the letter e or E.
6. No word appears in more than one title (compare in lower case). A word may repeat inside one title.
7. The titles are in case-insensitive alphabetical order through the array.
8. The sum of the `words` values is 20.
9. The last title has exactly 5 words.

### D3. Acrostic with exact counts

`ANSWERS["d3"]` is plain English prose in exactly 6 lines. Every rule must hold:

1. The first letters of the 6 lines, read from top to bottom, spell TOKENS (any letter case).
2. Line i (counting from 1) has exactly i + 3 words, so 4, 5, 6, 7, 8 and 9 words, 39 in all. A word is a maximal run of non-space characters.
3. No word appears twice anywhere in the text (compare in lower case, ignoring commas and periods).
4. Every line ends with a period, and there is no other period in the text.
5. There are exactly 3 commas in the whole text, and all of them are on line 5.
6. The total number of letters A-Z and a-z in the whole text is between 160 and 180 inclusive.
7. The word "budget" (any letter case) appears exactly once, on line 3.
8. The text contains no characters other than letters, spaces, newlines, commas, periods, apostrophes and hyphens.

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
    "b2": {"dates": ["YYYY-MM-DD", ...], "empty_months": ["YYYY-MM", ...]},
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
