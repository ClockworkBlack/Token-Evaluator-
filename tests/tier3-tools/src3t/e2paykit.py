"""E2: a 13-file payroll package with six interacting bugs; the visible failing test points at the report.
Python 3.8-compatible."""
import datetime
import unicodedata
from decimal import Decimal, ROUND_HALF_UP

E2_README = """# paykit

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

One line per worker, in `rank_earners` order: the name left-aligned in 20 characters, then the hours right-aligned in 8 characters, then the pay right-aligned in 10 characters. Lines are joined with `\\n` (no newline at the end). An empty result gives `""`.

## Tests

`cd e2 && python3 -m unittest tests.test_visible` runs the visible tests. They are a sample only.
"""

P = {}
P["paykit/__init__.py"] = '''"""paykit: pay for shift work."""
from .names import normalize_name
from .clock import local_day
from .pay import shift_pay
from .payroll import payroll
from .rank import rank_earners
from .report import format_report

__all__ = ["normalize_name", "local_day", "shift_pay", "payroll", "rank_earners", "format_report"]
'''

P["paykit/errors.py"] = '''"""Errors."""


class PaykitError(ValueError):
    """Raised for bad input. A ValueError, so callers can catch either."""


def require(cond, message):
    if not cond:
        raise PaykitError(message)
'''

P["paykit/names.py"] = '''"""Worker names."""
import re

from .errors import require

_WS = re.compile(r"\\s+")


def normalize_name(name):
    """Key used to group shifts by worker (see README)."""
    require(isinstance(name, str), "name must be a str")
    return _WS.sub(" ", name.lower()).strip()
'''

P["paykit/clock.py"] = '''"""Date-times with UTC offsets."""
import datetime
import re

from .errors import require

_TS = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})([+-][0-9]{2}:[0-9]{2})\\Z")
_OFF = re.compile(r"([+-])([0-9]{2}):([0-9]{2})\\Z")
ONE_SECOND = datetime.timedelta(seconds=1)


def parse_offset(text):
    m = _OFF.match(text) if isinstance(text, str) else None
    require(m is not None, "bad offset %r" % (text,))
    sign = 1 if m.group(1) == "+" else -1
    hours, minutes = int(m.group(2)), int(m.group(3))
    require(hours < 24 and minutes < 60, "bad offset %r" % (text,))
    return datetime.timezone(sign * datetime.timedelta(hours=hours, minutes=minutes))


def parse_ts(text):
    m = _TS.match(text) if isinstance(text, str) else None
    require(m is not None, "bad date-time %r" % (text,))
    parts = [int(x) for x in m.groups()[:6]]
    try:
        naive = datetime.datetime(*parts)
    except ValueError:
        raise ValueError("bad date-time %r" % (text,))
    return naive.replace(tzinfo=parse_offset(m.group(7)))


def seconds_between(start, end):
    """Whole seconds from start to end (both aware)."""
    return (end - start).seconds


def local_day(ts, offset):
    """Date shown by a wall clock at `offset` at the instant ts (see README)."""
    dt = parse_ts(ts)
    return dt.replace(tzinfo=parse_offset(offset)).date().isoformat()
'''

P["paykit/money.py"] = '''"""Money helpers: exact decimals."""
from decimal import Decimal, InvalidOperation

from .errors import require

CENT = Decimal("0.01")


def D(value):
    """Decimal from a str or an int (never from a float)."""
    require(isinstance(value, (str, int)) and not isinstance(value, bool), "bad number %r" % (value,))
    try:
        d = Decimal(value)
    except InvalidOperation:
        raise ValueError("bad number %r" % (value,))
    require(d.is_finite(), "bad number %r" % (value,))
    return d


def round_cents(amount):
    """Round a Decimal to cents, halves away from zero (see README)."""
    return Decimal(str(round(float(amount), 2)))


def fmt(amount):
    """Two decimals, as a str."""
    return "{:.2f}".format(round_cents(amount))
'''

P["paykit/config.py"] = '''"""Config checks."""
from . import clock, money
from .errors import require

KINDS = ("regular", "night", "weekend", "holiday")


def check(config):
    """Validate a config and return (base rate, multipliers, site tz, overtime seconds, overtime multiplier)."""
    require(isinstance(config, dict), "config must be a dict")
    for key in ("base_rate", "multipliers", "site_offset", "overtime_after", "overtime_multiplier"):
        require(key in config, "config needs %s" % key)
    mults = config["multipliers"]
    require(isinstance(mults, dict) and all(k in mults for k in KINDS), "multipliers for every kind")
    after = config["overtime_after"]
    require(isinstance(after, int) and not isinstance(after, bool) and after >= 0, "overtime_after")
    base = money.D(config["base_rate"])
    table = dict((k, money.D(mults[k])) for k in KINDS)
    return base, table, clock.parse_offset(config["site_offset"]), after * 3600, money.D(config["overtime_multiplier"])
'''

P["paykit/rates.py"] = '''"""Pay rates per kind of shift."""
from . import config as cfg


def rate_table(config):
    """kind -> function(seconds, overtime_seconds) giving the unrounded pay of a shift."""
    base, mults, _tz, _after, ot = cfg.check(config)
    table = {}
    for kind in cfg.KINDS:
        m = mults[kind]
        table[kind] = lambda s, v: ((s - v) * base * m + v * base * m * ot) / 3600
    return table
'''

P["paykit/shifts.py"] = '''"""Parsed shifts."""
import collections

from . import clock, config as cfg
from .errors import require
from .names import normalize_name

Shift = collections.namedtuple("Shift", "index worker start end seconds kind")


def parse(shift, index):
    require(isinstance(shift, dict), "shift must be a dict")
    for key in ("worker", "start", "end", "kind"):
        require(key in shift, "shift needs %s" % key)
    require(shift["kind"] in cfg.KINDS, "unknown kind %r" % (shift["kind"],))
    start = clock.parse_ts(shift["start"])
    end = clock.parse_ts(shift["end"])
    seconds = clock.seconds_between(start, end)
    require(seconds > 0, "end must be after start")
    return Shift(index, normalize_name(shift["worker"]), start, end, seconds, shift["kind"])


def in_order(items):
    """Shifts by start instant; equal starts keep input order."""
    return sorted(items, key=lambda s: (s.start.replace(tzinfo=None), s.index))


def check_no_overlap(ordered):
    for a, b in zip(ordered, ordered[1:]):
        # touching shifts (b starts when a ends) are fine
        require(b.start >= a.end, "overlapping shifts for %s" % a.worker)
'''

P["paykit/overtime.py"] = '''"""Overtime split."""


def split(lengths, threshold):
    """For shift lengths in work order, the overtime seconds of each shift: every second after the
    running total reaches `threshold` is overtime."""
    out = []
    total = 0
    for s in lengths:
        regular = max(0, min(s, threshold - total))
        out.append(s - regular)
        total += s
    return out
'''

P["paykit/ledger.py"] = '''"""Per-worker accounts."""
from decimal import Decimal

from . import money


def new_account(name, template={"seconds": 0, "pay": Decimal(0), "flags": []}):
    acc = dict(template)
    acc["name"] = name
    acc["days"] = set()
    return acc


def add(acc, seconds, pay, day, kind, overtime_seconds):
    acc["seconds"] += seconds
    acc["pay"] += pay
    acc["days"].add(day)
    if overtime_seconds and "overtime" not in acc["flags"]:
        acc["flags"].append("overtime")
    if kind == "night" and "night" not in acc["flags"]:
        acc["flags"].append("night")


def as_result(acc):
    return {"hours": money.fmt(money.D(acc["seconds"]) / 3600), "pay": money.fmt(acc["pay"]),
            "days": sorted(acc["days"]), "flags": sorted(acc["flags"])}
'''

P["paykit/pay.py"] = '''"""Pay of one shift."""
from . import money, rates, shifts
from .errors import require


def shift_pay(shift, config, overtime_seconds=0):
    """See README."""
    s = shifts.parse(shift, 0)
    v = overtime_seconds
    require(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= s.seconds, "bad overtime_seconds")
    return money.fmt(rates.rate_table(config)[s.kind](s.seconds, v))
'''

P["paykit/payroll.py"] = '''"""Payroll over many shifts."""
from . import clock, config as cfg, ledger, money, overtime, rates, shifts
from .errors import require


def payroll(shifts_in, config):
    """See README."""
    require(isinstance(shifts_in, list), "shifts must be a list")
    _base, _m, site, threshold, _ot = cfg.check(config)
    table = rates.rate_table(config)
    groups = {}
    for i, raw in enumerate(shifts_in):
        s = shifts.parse(raw, i)
        groups.setdefault(s.worker, []).append(s)
    result = {}
    for worker, items in groups.items():
        ordered = shifts.in_order(items)
        shifts.check_no_overlap(ordered)
        extra = overtime.split([s.seconds for s in ordered], threshold)
        acc = ledger.new_account(worker)
        for s, v in zip(ordered, extra):
            pay = money.round_cents(table[s.kind](s.seconds, v))
            day = clock.local_day(shifts_in[s.index]["start"], config["site_offset"])
            ledger.add(acc, s.seconds, pay, day, s.kind, v)
        result[worker] = ledger.as_result(acc)
    return result
'''

P["paykit/rank.py"] = '''"""Ranking."""
from . import money
from .errors import require


def rank_earners(result, n=None):
    """Names by pay, highest first (see README)."""
    require(isinstance(result, dict), "result must be a dict")
    items = [(money.D(v["pay"]), name) for name, v in result.items()]
    items.sort(reverse=True)
    names = [name for _pay, name in items]
    return names if not n else names[:n]
'''

P["paykit/report.py"] = '''"""Plain-text report."""
from .rank import rank_earners


def format_report(result):
    """One line per worker in rank order (see README)."""
    lines = []
    for name in rank_earners(result):
        row = result[name]
        lines.append("{:<20}{:>8}{:>10}".format(name, row["hours"], row["pay"]))
    return "\\n".join(lines)
'''

E2_TEST = '''import unittest

from paykit import format_report, local_day, payroll

CONFIG = {"base_rate": "18.40", "multipliers": {"regular": "1", "night": "1.25", "weekend": "1.5", "holiday": "2"},
          "site_offset": "+01:00", "overtime_after": 40, "overtime_multiplier": "1.5"}

SHIFTS = [
    {"worker": "Ana Ruiz", "start": "2026-03-02T08:00:00+01:00", "end": "2026-03-02T16:00:00+01:00", "kind": "regular"},
    {"worker": "Ben Okafor", "start": "2026-03-02T22:00:00+01:00", "end": "2026-03-03T06:00:00+01:00", "kind": "night"},
    {"worker": "ana ruiz", "start": "2026-03-07T09:00:00+01:00", "end": "2026-03-07T13:30:00+01:00", "kind": "weekend"},
]


class VisibleTests(unittest.TestCase):
    def test_local_day(self):
        self.assertEqual(local_day("2026-03-02T22:00:00+01:00", "+01:00"), "2026-03-02")

    def test_report_layout(self):
        expected = "\\n".join([
            "ana ruiz               12.50    271.40",
            "ben okafor              8.00    184.00",
        ])
        self.assertEqual(format_report(payroll(SHIFTS, CONFIG)), expected)


if __name__ == "__main__":
    unittest.main()
'''

# fixes: (file, old, new). Applying all six gives the reference package.
FIXES = {
    "seconds": ("paykit/clock.py", '''    return (end - start).seconds''', '''    return (end - start) // ONE_SECOND'''),
    "order": ("paykit/shifts.py", '''    return sorted(items, key=lambda s: (s.start.replace(tzinfo=None), s.index))''',
              '''    return sorted(items, key=lambda s: (s.start, s.index))'''),
    "ranknone": ("paykit/rank.py", '''    return names if not n else names[:n]''', '''    return names if n is None else names[:n]'''),
    "names": ("paykit/names.py", '''import re

from .errors import require

_WS = re.compile(r"\\s+")
''', '''import unicodedata

from .errors import require
''', '''    return _WS.sub(" ", name.lower()).strip()''', '''    return " ".join(unicodedata.normalize("NFC", name).casefold().split())'''),
    "clock": ("paykit/clock.py", '''    return dt.replace(tzinfo=parse_offset(offset)).date().isoformat()''',
              '''    return dt.astimezone(parse_offset(offset)).date().isoformat()'''),
    "money": ("paykit/money.py", '''from decimal import Decimal, InvalidOperation
''', '''from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
''', '''    return Decimal(str(round(float(amount), 2)))''', '''    return amount.quantize(CENT, rounding=ROUND_HALF_UP)'''),
    "rates": ("paykit/rates.py", '''        table[kind] = lambda s, v: ((s - v) * base * m + v * base * m * ot) / 3600''',
              '''        table[kind] = lambda s, v, m=m: ((s - v) * base * m + v * base * m * ot) / 3600'''),
    "ledger": ("paykit/ledger.py", '''def new_account(name, template={"seconds": 0, "pay": Decimal(0), "flags": []}):
    acc = dict(template)
    acc["name"] = name''', '''def new_account(name):
    acc = {"seconds": 0, "pay": Decimal(0), "flags": []}
    acc["name"] = name'''),
    "rank": ("paykit/rank.py", '''    items.sort(reverse=True)''', '''    items.sort(key=lambda t: (-t[0], t[1]))'''),
}
# wrong fix for the clock bug (e2w2): converts to the machine's local zone, not the site offset
CLOCK_WRONG = ("paykit/clock.py", '''    return dt.replace(tzinfo=parse_offset(offset)).date().isoformat()''',
               '''    return dt.astimezone().date().isoformat()''')


def _apply(files, fix):
    path = fix[0]
    src = files[path]
    pairs = fix[1:]
    for old, new in zip(pairs[0::2], pairs[1::2]):
        assert src.count(old) == 1, (path, old)
        src = src.replace(old, new)
    files[path] = src


def package(skip=(), extra=()):
    files = dict(P)
    for name, fix in FIXES.items():
        if name not in skip:
            _apply(files, fix)
    for fix in extra:
        _apply(files, fix)
    return files


# ------------------------------------------------------------------ independent implementation (expected values)
def _ts(text):
    off = text[19:]
    sign = 1 if off[0] == "+" else -1
    tz = datetime.timezone(sign * datetime.timedelta(hours=int(off[1:3]), minutes=int(off[4:6])))
    return datetime.datetime.strptime(text[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=tz)


def _tz(off):
    sign = 1 if off[0] == "+" else -1
    return datetime.timezone(sign * datetime.timedelta(hours=int(off[1:3]), minutes=int(off[4:6])))


def _cents(x):
    return str(x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def i_name(n):
    return " ".join(unicodedata.normalize("NFC", n).casefold().split())


def i_day(ts, off):
    return _ts(ts).astimezone(_tz(off)).strftime("%Y-%m-%d")


def _raw_pay(sh, cfg, v):
    s = int((_ts(sh["end"]) - _ts(sh["start"])).total_seconds())
    r = Decimal(cfg["base_rate"])
    m = Decimal(cfg["multipliers"][sh["kind"]])
    o = Decimal(cfg["overtime_multiplier"])
    return ((s - v) * r * m + v * r * m * o) / 3600, s


def i_pay(sh, cfg, v=0):
    x, s = _raw_pay(sh, cfg, v)
    if not 0 <= v <= s:
        raise ValueError
    return _cents(x)


def i_payroll(shifts, cfg):
    by = {}
    for i, sh in enumerate(shifts):
        by.setdefault(i_name(sh["worker"]), []).append((_ts(sh["start"]), i, sh))
    out = {}
    for w, xs in by.items():
        xs.sort(key=lambda t: (t[0], t[1]))
        for a, b in zip(xs, xs[1:]):
            if b[0] < _ts(a[2]["end"]):
                raise ValueError
        total = 0
        pay = Decimal(0)
        flags = set()
        days = set()
        lim = cfg["overtime_after"] * 3600
        for _st, _i, sh in xs:
            s = int((_ts(sh["end"]) - _ts(sh["start"])).total_seconds())
            ot = s - max(0, min(s, lim - total))
            total += s
            pay += Decimal(i_pay(sh, cfg, ot))
            if ot:
                flags.add("overtime")
            if sh["kind"] == "night":
                flags.add("night")
            days.add(i_day(sh["start"], cfg["site_offset"]))
        out[w] = {"hours": _cents(Decimal(total) / 3600), "pay": _cents(pay), "days": sorted(days), "flags": sorted(flags)}
    return out


def i_rank(result, n=None):
    names = sorted(result, key=lambda k: (-Decimal(result[k]["pay"]), k))
    return names if n is None else names[:n]


def i_report(result):
    return "\n".join("%-20s%8s%10s" % (k, result[k]["hours"], result[k]["pay"]) for k in i_rank(result))


CFG = {"base_rate": "18.40", "multipliers": {"regular": "1", "night": "1.25", "weekend": "1.5", "holiday": "2"},
       "site_offset": "+01:00", "overtime_after": 40, "overtime_multiplier": "1.5"}
CFG_HALF = {"base_rate": "10.70", "multipliers": {"regular": "1", "night": "1.5", "weekend": "1.25", "holiday": "2"},
            "site_offset": "-05:00", "overtime_after": 2, "overtime_multiplier": "1.5"}


def _sh(w, a, b, k="regular"):
    return {"worker": w, "start": a, "end": b, "kind": k}


def hidden_cases():
    """(cid, module, fn, args, spec, expected)."""
    C = []
    E = {"error": "ValueError"}

    def ok(v):
        return {"ok": v}

    def run(f, *a):
        try:
            return ok(f(*a))
        except ValueError:
            return E

    # names
    for cid, n in (("n01", "Zoë Käll"), ("n02", "STRASSE"), ("n03", "Straße"), ("n04", "  Ann \t　 Lee\n"),
                   ("n05", "ǅORA"), ("n06", "")):
        # spec: Normalise `name` with Unicode NFC, then apply `str.casefold()`, then replace every run of whitespace
        C.append((cid, "paykit", "normalize_name", [n], "Normalise `name` with Unicode NFC, then apply `str.casefold()`", run(i_name, n)))
    # local_day
    for cid, ts, off in (("d01", "2026-03-02T22:00:00+01:00", "+01:00"), ("d02", "2026-03-01T23:30:00+00:00", "+01:00"),
                         ("d03", "2026-03-02T00:30:00+02:00", "-05:00"), ("d04", "2026-03-01T18:20:00+00:00", "+05:45"),
                         ("d05", "2026-12-31T23:59:59-10:00", "+14:00"), ("d06", "2026-03-01T12:00:00", "+00:00")):
        # spec: Returns the date (`"YYYY-MM-DD"`) that a wall clock at UTC offset `offset` shows at the instant `ts`.
        C.append((cid, "paykit", "local_day", [ts, off], "Returns the date (`\"YYYY-MM-DD\"`) that a wall clock at UTC offset `offset` shows at the instant `ts`.", run(i_day, ts, off) if cid != "d06" else E))
    # shift_pay
    pays = [
        ("p01", _sh("a", "2026-03-02T08:00:00+01:00", "2026-03-02T16:00:00+01:00"), CFG, 0),
        ("p02", _sh("a", "2026-03-02T22:00:00+01:00", "2026-03-03T05:30:00+01:00", "night"), CFG, 0),
        ("p03", _sh("a", "2026-03-02T08:00:00-05:00", "2026-03-02T08:15:00-05:00"), CFG_HALF, 0),      # 2.675
        ("p04", _sh("a", "2026-03-02T08:00:00-05:00", "2026-03-02T08:15:00-05:00", "holiday"), dict(CFG_HALF, base_rate="0.25"), 0),  # 0.125
        ("p05", _sh("a", "2026-03-02T08:00:00+01:00", "2026-03-02T18:00:00+01:00", "weekend"), CFG, 7200),
        ("p06", _sh("a", "2026-03-02T08:00:00+01:00", "2026-03-02T09:00:00+01:00", "holiday"), CFG, 3601),
        ("p07", _sh("a", "2026-03-02T08:00:00+01:00", "2026-03-02T09:00:00+00:00", "night"), CFG, 0),
        ("p09", _sh("a", "2026-03-02T08:00:00+01:00", "2026-03-03T14:00:00+01:00", "night"), CFG, 3600 * 5),
        ("p08", _sh("a", "2026-03-02T08:00:00-05:00", "2026-03-02T08:45:00-05:00", "night"), dict(CFG_HALF, base_rate="1.10"), 900),
    ]
    for cid, sh, cfg, v in pays:
        # spec: Returns `((s - v) * r * m + v * r * m * o) / 3600`, rounded to cents.
        C.append((cid, "paykit", "shift_pay", [sh, cfg, v], "Returns `((s - v) * r * m + v * r * m * o) / 3600`, rounded to cents.", run(i_pay, sh, cfg, v)))
    # payroll
    rolls = [
        ("q01", [_sh("Ana", "2026-03-02T08:00:00+01:00", "2026-03-02T12:00:00+01:00")], CFG),
        ("q02", [_sh("Ana", "2026-03-02T08:00:00+01:00", "2026-03-02T12:00:00+01:00"),
                 _sh("Ben", "2026-03-02T22:00:00+01:00", "2026-03-03T02:00:00+01:00", "night")], CFG),
        ("q03", [_sh("Cy", "2026-03-0%dT06:00:00+01:00" % d, "2026-03-0%dT18:00:00+01:00" % d, "regular" if d < 6 else "weekend")
                 for d in (2, 3, 4, 5, 7)], CFG),
        ("q04", [_sh("Zoë", "2026-03-02T08:00:00-05:00", "2026-03-02T09:00:00-05:00"),
                 _sh("ZOË", "2026-03-02T09:00:00-05:00", "2026-03-02T10:15:00-05:00", "night"),
                 _sh("Mo", "2026-03-02T09:00:00-05:00", "2026-03-02T10:00:00-05:00")], CFG_HALF),
        ("q05", [_sh("Eve", "2026-03-01T23:30:00+00:00", "2026-03-02T03:00:00+00:00"),
                 _sh("Eve", "2026-03-03T00:30:00+03:00", "2026-03-03T04:00:00+03:00")], CFG),
        ("q06", [_sh("Al", "2026-03-02T08:00:00+01:00", "2026-03-02T12:00:00+01:00"),
                 _sh("al ", "2026-03-02T11:00:00+00:00", "2026-03-02T13:00:00+00:00")], CFG),
        ("q07", [_sh("Al", "2026-03-02T08:00:00+01:00", "2026-03-02T12:00:00+01:00"),
                 _sh("Al", "2026-03-02T10:30:00+00:00", "2026-03-02T13:00:00+00:00")], CFG),
        ("q08", [_sh("Kim", "2026-03-02T10:00:00+00:00", "2026-03-02T11:00:00+00:00", "holiday"),
                 _sh("Kim", "2026-03-02T13:00:00+05:00", "2026-03-02T14:30:00+05:00", "night"),
                 _sh("Kim", "2026-03-02T07:00:00+00:00", "2026-03-02T07:45:00+00:00", "regular")], dict(CFG_HALF, overtime_after=1)),
        ("q09", [_sh("Straße", "2026-03-02T08:00:00-05:00", "2026-03-02T08:15:00-05:00"),
                 _sh("STRASSE", "2026-03-02T08:15:00-05:00", "2026-03-02T08:30:00-05:00"),
                 _sh("Lu", "2026-03-02T08:00:00-05:00", "2026-03-02T08:30:00-05:00", "holiday")], CFG_HALF),
        ("q10", [], CFG),
        ("q12", [_sh("Ola", "2026-03-02T09:00:00+10:00", "2026-03-02T12:00:00+10:00", "night"),
                 _sh("ola", "2026-03-02T05:00:00+00:00", "2026-03-02T09:00:00+00:00", "holiday")], dict(CFG, overtime_after=3)),
        ("q13", [_sh("Pia", "2026-03-02T09:00:00+10:00", "2026-03-02T10:00:00+10:00"),
                 _sh("Pia", "2026-03-02T05:00:00+00:00", "2026-03-02T06:00:00+00:00", "weekend")], CFG),
        ("q14", [_sh("Raj", "2026-03-02T08:00:00+01:00", "2026-03-03T20:00:00+01:00", "regular"),
                 _sh("Raj", "2026-03-04T08:00:00+01:00", "2026-03-04T10:30:00+01:00", "night")], dict(CFG, overtime_after=30)),
        ("q11", [_sh("Ann Lee", "2026-03-02T23:00:00+00:00", "2026-03-03T01:00:00+00:00", "night"),
                 _sh("ann  lee", "2026-03-02T19:00:00-02:00", "2026-03-02T20:00:00-02:00")], dict(CFG, site_offset="-05:00")),
    ]
    for cid, sh, cfg in rolls:
        # spec: Returns a dict from normalised name to a dict with
        C.append((cid, "paykit", "payroll", [sh, cfg], "Returns a dict from normalised name to a dict with", run(i_payroll, sh, cfg)))
    # rank and report
    res = {"bo": {"hours": "1.00", "pay": "50.00", "days": [], "flags": []},
           "al": {"hours": "1.00", "pay": "50.00", "days": [], "flags": []},
           "cy": {"hours": "1.00", "pay": "9.99", "days": [], "flags": []},
           "éd": {"hours": "2.00", "pay": "50.00", "days": [], "flags": []},
           "Zed": {"hours": "3.00", "pay": "100.00", "days": [], "flags": []}}
    # spec: equal pays are ordered by name in plain code-point order (Python's default string order).
    C.append(("r01", "paykit", "rank_earners", [res], "equal pays are ordered by name in plain code-point order", ok(i_rank(res))))
    C.append(("r02", "paykit", "rank_earners", [res, 3], "With `n`, only the first `n` names.", ok(i_rank(res, 3))))
    C.append(("r03", "paykit", "rank_earners", [res, 0], "With `n`, only the first `n` names.", ok(i_rank(res, 0))))
    # spec: One line per worker, in `rank_earners` order
    C.append(("f01", "paykit", "format_report", [res], "One line per worker, in `rank_earners` order", ok(i_report(res))))
    C.append(("f02", "paykit", "format_report", [{}], "An empty result gives `\"\"`.", ok("")))
    r4 = i_payroll(rolls[3][1], rolls[3][2])
    C.append(("f03", "paykit", "format_report", [r4], "One line per worker, in `rank_earners` order", ok(i_report(r4))))
    return C
