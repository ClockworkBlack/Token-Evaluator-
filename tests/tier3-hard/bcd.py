#!/usr/bin/env python3
"""Families B (reasoning), C (long-context corpus) and D (instruction following) of the tier3 hard suite.

Single module, standard library only, Python 3.8-compatible.  Imported by build3.py (prompt text),
grade3.py (GRADE) and check3.py (selfcheck, WRONG, REF, KEYS).  Run directly for the module's own self-test:

    python3 tests/tier3-hard/bcd.py

API
    PROMPT          dict "B1".."D3" -> markdown section text (C1 holds the data dictionary and the full corpus)
    FORMAT_ANSWERS  dict "b1".."d3" -> the ANSWERS example line for that key (types only); "d_note" -> the D note
    REF             dict task -> reference value as it appears in ANSWERS
    KEYS            JSON-able ground truth
    GRADE           dict task -> fn(value) -> (score 0..1, detail); never raises; pass == (score == 1.0)
    WRONG           dict task -> {"w1": v, "w2": v, ...}; every value grades < 1.0
    HARD_KNOB       {"b2hard": bundle, "d2hard": bundle}; bundle = dict(PROMPT, FORMAT, REF, GRADE, WRONG)
    FLOOR_TASKS     ["C3"]
    selfcheck()     list of failure strings (empty = all good)
"""
import calendar
import datetime as _dt
import itertools
import json
import random
import re
import sys
from decimal import Decimal, InvalidOperation
from fractions import Fraction

TASKS = ["B1", "B2", "B3", "C1", "C2", "C3", "D1", "D2", "D3"]
FLOOR_TASKS = ["C3"]


def _safe(fn):
    """Wrap a grader so that it never raises and always returns (float, str)."""
    def wrapper(value):
        try:
            score, detail = fn(value)
            return (float(score), str(detail))
        except Exception as exc:  # any exception => zero with a reason
            return (0.0, "grader error: %s" % type(exc).__name__)
    wrapper.__name__ = getattr(fn, "__name__", "grade")
    return wrapper


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


# ---------------------------------------------------------------------------------------------
# Family B
# ---------------------------------------------------------------------------------------------

def _b1_key_fraction():
    used = Fraction(32, 10) * 2 ** 30                       # bytes, exact
    over = used - 2 * 10 ** 9
    blocks = -((-over) // (100 * 10 ** 6))                  # ceiling
    cents = int(blocks) * 15
    return "%d.%02d" % (cents // 100, cents % 100)


def _b1_key_decimal():
    used = Decimal("3.2") * Decimal(2 ** 30)
    over_mb = (used - Decimal(2000000000)) / Decimal(1000000)
    blocks = (over_mb / Decimal(100)).to_integral_value(rounding="ROUND_CEILING")
    return str((blocks * Decimal("0.15")).quantize(Decimal("0.01")))


_B1_TEXT = """### B1. Mobile data overage

A plan includes 2 GB of data, where 1 GB = 1,000,000,000 bytes. Use above that is billed at $0.15 for every started block of 100 MB (1 MB = 1,000,000 bytes). A phone reports 3.2 GiB used (1 GiB = 2^30 bytes). What is the overage charge?

`ANSWERS["b1"]` is a string with two decimals and no currency sign, for example `"1.05"`."""


@_safe
def _grade_b1(v):
    # spec: "`ANSWERS[\"b1\"]` is a string with two decimals" (form is graded by value; family D tests form)
    if isinstance(v, bool) or not isinstance(v, (str, int, float)):
        return 0.0, "b1: wrong type"
    s = str(v).strip().replace("$", "")
    try:
        d = Decimal(s)
    except InvalidOperation:
        return 0.0, "b1: not a number"
    return (1.0, "b1 ok") if d == Decimal("2.25") else (0.0, "b1: wrong value")


# --- B2 -------------------------------------------------------------------------------------

_B2_HOLIDAYS = ["2027-04-30", "2027-08-30", "2027-12-30", "2027-12-31"]


def _b2_compute(holidays):
    """Way 1: datetime / calendar."""
    hol = set(holidays)
    dates = []
    for m in range(1, 13):
        last = calendar.monthrange(2027, m)[1]
        d = _dt.date(2027, m, min(30, last))
        while d.weekday() >= 5 or d.isoformat() in hol:
            d += _dt.timedelta(days=1)
        dates.append(d.isoformat())
    months = set(x[:7] for x in dates)
    empty = ["2027-%02d" % m for m in range(1, 13) if ("2027-%02d" % m) not in months]
    return dates, empty


def _zeller_dow(y, m, d):
    """0 = Saturday ... 6 = Friday (Zeller's congruence, Gregorian)."""
    if m < 3:
        m += 12
        y -= 1
    k, j = y % 100, y // 100
    return (d + (13 * (m + 1)) // 5 + k + k // 4 + j // 4 + 5 * j) % 7


def _b2_compute_zeller(holidays):
    """Way 2: Zeller weekday plus manual month arithmetic (no datetime weekday)."""
    hol = set(holidays)
    mlen = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]   # 2027 is not a leap year (2027 % 4 != 0)
    dates = []
    for m in range(1, 13):
        y, mm, d = 2027, m, min(30, mlen[m - 1])
        while True:
            z = _zeller_dow(y, mm, d)
            iso = "%04d-%02d-%02d" % (y, mm, d)
            if z not in (0, 1) and iso not in hol:       # 0 Saturday, 1 Sunday
                break
            d += 1
            ml = 31 if mm == 12 else mlen[mm - 1]
            if d > ml:
                d, mm = 1, mm + 1
                if mm > 12:
                    mm, y = 1, y + 1
        dates.append("%04d-%02d-%02d" % (y, mm, d))
    present = set()
    for x in dates:
        present.add(x[:7])
    empty = [("2027-%02d" % m) for m in range(1, 13) if ("2027-%02d" % m) not in present]
    return dates, empty


_B2_KEY_DATES, _B2_KEY_EMPTY = _b2_compute([])
_B2N_HOL = ["2028-01-03", "2028-02-29", "2028-03-01", "2028-05-01", "2028-05-29", "2028-07-01", "2028-07-04", "2028-09-04",
            "2028-11-23", "2028-12-25", "2028-12-29", "2028-12-31", "2029-01-01", "2029-01-02"]


def _b2n_compute(holidays, due_days=10, feb=29, weekend_holidays_count=False):
    """Way 1: datetime / calendar. Returns dict(billing, due, empty_months, business_days)."""
    hol = set(holidays)

    def bd(d):
        return d.weekday() < 5 and d.isoformat() not in hol

    billing, due = [], []
    for m in range(1, 13):
        last = calendar.monthrange(2028, m)[1] if (m != 2 or feb == 29) else 28
        d = _dt.date(2028, m, min(30, last))
        while not bd(d):
            d += _dt.timedelta(days=1)
        billing.append(d.isoformat())
        x, n = d, 0
        while n < due_days:
            x += _dt.timedelta(days=1)
            if bd(x):
                n += 1
        due.append(x.isoformat())
    months = set(x[:7] for x in billing)
    empty = ["2028-%02d" % m for m in range(1, 13) if ("2028-%02d" % m) not in months]
    weekdays = sum(1 for i in range(366) if (_dt.date(2028, 1, 1) + _dt.timedelta(days=i)).weekday() < 5)
    if weekend_holidays_count:   # the mistake: every listed 2028 date is taken off, even one on a weekend
        cnt = weekdays - sum(1 for h in hol if h.startswith("2028"))
    else:
        cnt = weekdays - sum(1 for h in hol if h.startswith("2028") and _dt.date.fromisoformat(h).weekday() < 5)
    return {"billing": billing, "due": due, "empty_months": empty, "business_days": cnt}


def _b2n_compute_zeller(holidays):
    """Way 2: Zeller weekday plus manual month arithmetic (no datetime weekday, no calendar module)."""
    hol = set(holidays)
    mlen = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]   # 2028 is a leap year (divisible by 4, not by 100)

    def nxt(y, m, d):
        d += 1
        ml = mlen[m - 1] if y == 2028 else (31 if m == 1 else 28)
        if d > ml:
            d, m = 1, m + 1
            if m > 12:
                m, y = 1, y + 1
        return y, m, d

    def iso(y, m, d):
        return "%04d-%02d-%02d" % (y, m, d)

    def bd(y, m, d):
        return _zeller_dow(y, m, d) not in (0, 1) and iso(y, m, d) not in hol

    billing, due = [], []
    for m in range(1, 13):
        y, mm, d = 2028, m, min(30, mlen[m - 1])
        while not bd(y, mm, d):
            y, mm, d = nxt(y, mm, d)
        billing.append(iso(y, mm, d))
        n = 0
        while n < 10:
            y, mm, d = nxt(y, mm, d)
            if bd(y, mm, d):
                n += 1
        due.append(iso(y, mm, d))
    present = set(x[:7] for x in billing)
    empty = [("2028-%02d" % m) for m in range(1, 13) if ("2028-%02d" % m) not in present]
    cnt = 0
    y, m, d = 2028, 1, 1
    while y == 2028:
        if bd(y, m, d):
            cnt += 1
        y, m, d = nxt(y, m, d)
    return {"billing": billing, "due": due, "empty_months": empty, "business_days": cnt}


_B2N_KEY = _b2n_compute(_B2N_HOL)

_B2N_TEXT = """### B2. Billing dates

A subscription bills on the 30th of each month of 2028, or on the last day of a month with fewer than 30 days. A business day is a day that is not a Saturday, not a Sunday and not one of these public holidays: %s. If the nominal billing date is not a business day, billing moves to the next business day, even when that day is in the next month or in 2029. The payment for each billing is due on the 10th business day after the billing date (the first business day after the billing date is day 1).

List the 12 billing dates and the 12 due dates for the 12 nominal dates of 2028 (January to December), in order, as YYYY-MM-DD. List the months of 2028 (YYYY-MM) in which no billing happens (a billing date in 2029 does not count for any month of 2028). Give the number of business days from 1 January to 31 December 2028 inclusive.

`ANSWERS["b2"]` is a dict: `{"billing": [...12 strings...], "due": [...12 strings...], "empty_months": [...strings...], "business_days": 0}`. `empty_months` is an empty list if every month has a billing.""" % ", ".join(_B2N_HOL)


_B2_TEXT = """### B2. Billing dates

A subscription bills on the 30th of each month, or on the last day of a month with fewer than 30 days. If that date is a Saturday or Sunday, billing moves to the following Monday, even when that Monday is in the next month. List the 12 actual billing dates for the 12 nominal dates of 2027 (January to December), in order, as YYYY-MM-DD. Also list the months of 2027 (YYYY-MM) in which no billing happens.

`ANSWERS["b2"]` is a dict: `{"dates": [...12 strings...], "empty_months": [...strings...]}`. `empty_months` is an empty list if every month has a billing."""


def _make_b2_grade(key_dates, key_empty):
    @_safe
    def grade(v):
        # spec: "List the 12 actual billing dates ... in order" and "list the months ... in which no billing happens"
        if not isinstance(v, dict):
            return 0.0, "b2: not a dict"
        dates, empty = v.get("dates"), v.get("empty_months")
        right = 0
        if isinstance(dates, (list, tuple)):
            for i in range(12):
                if i < len(dates) and dates[i] == key_dates[i]:
                    right += 1
            if len(dates) != 12:
                right = max(0, right - 0)    # position match only; length is reported below
        empty_ok = isinstance(empty, (list, tuple)) and all(isinstance(x, str) for x in empty) \
            and sorted(empty) == sorted(key_empty)
        score = (right + (1 if empty_ok else 0)) / 13.0
        if right == 12 and empty_ok and isinstance(dates, (list, tuple)) and len(dates) == 12:
            return 1.0, "b2 ok"
        if right == 12 and empty_ok:
            score = 12.0 / 13.0
        return score, "b2: %d/12 dates in place, empty_months %s" % (right, "ok" if empty_ok else "wrong")
    return grade


_grade_b2 = _make_b2_grade(_B2_KEY_DATES, _B2_KEY_EMPTY)
_grade_b2 = _make_b2_grade(_B2_KEY_DATES, _B2_KEY_EMPTY)


def _b2_wrong():
    w1 = list(_B2_KEY_DATES)
    w1[0], w1[1], w1[9] = "2027-01-30", "2027-02-28", "2027-10-30"      # weekend dates not rolled
    return {
        "w1": {"dates": w1, "empty_months": []},
        "w2": {"dates": list(_B2_KEY_DATES), "empty_months": []},
        "w3": {"dates": list(_B2_KEY_DATES), "empty_months": ["2027-01"]},
    }


@_safe
def _grade_b2n(v):
    # spec: "List the 12 billing dates and the 12 due dates ... List the months of 2028 ... Give the number of business days"
    if not isinstance(v, dict):
        return 0.0, "b2: not a dict"
    right, bad = 0, []
    for name in ("billing", "due"):
        got = v.get(name)
        n = 0
        if isinstance(got, (list, tuple)):
            n = sum(1 for i in range(12) if i < len(got) and got[i] == _B2N_KEY[name][i])
        if n == 12 and isinstance(got, (list, tuple)) and len(got) == 12:
            right += 12
        else:
            right += n if n < 12 else 11
            bad.append("%s %d/12" % (name, n))
    e = v.get("empty_months")
    if isinstance(e, (list, tuple)) and all(isinstance(x, str) for x in e) and sorted(e) == _B2N_KEY["empty_months"]:
        right += 1
    else:
        bad.append("empty_months")
    if _is_int(v.get("business_days")) and v["business_days"] == _B2N_KEY["business_days"]:
        right += 1
    else:
        bad.append("business_days")
    if not bad:
        return 1.0, "b2 ok"
    return right / 26.0, "b2: wrong parts: %s" % ", ".join(bad)


def _b2n_wrong():
    def val(r):
        return {"billing": r["billing"], "due": r["due"], "empty_months": r["empty_months"], "business_days": r["business_days"]}
    k = _B2N_KEY
    return {
        "w1": val(_b2n_compute([])),                                     # holidays ignored
        "w2": dict(val(k), due=_b2n_compute(_B2N_HOL, due_days=9)["due"]),   # the billing date counted as day 1
        "w3": val(_b2n_compute(_B2N_HOL, feb=28)),                      # 2028 taken as a common year
        "w4": dict(val(k), business_days=_b2n_compute(_B2N_HOL, weekend_holidays_count=True)["business_days"]),
        "w5": dict(val(k), empty_months=[]),
    }


# --- B3 -------------------------------------------------------------------------------------

_B3_BAD = ("AA", "BCB", "ACB", "CAC", "CCC")
_B3_N = 11


def _b3_brute(n=_B3_N, bad=_B3_BAD, ends_differ=True, ends_same=False):
    c = 0
    for t in itertools.product("ABC", repeat=n):
        s = "".join(t)
        if any(b in s for b in bad):
            continue
        if ends_differ and s[0] == s[-1]:
            continue
        if ends_same and s[0] != s[-1]:
            continue
        c += 1
    return c


def _b3_dp(n=_B3_N, bad=_B3_BAD):
    """Transfer-state count: state = (first letter, last two letters)."""
    total = 0
    for first in "ABC":
        states = {(first,): 1}
        for _ in range(n - 1):
            nxt = {}
            for st, cnt in states.items():
                for x in "ABC":
                    ns = st + (x,)
                    if any("".join(ns[-len(b):]) == b for b in bad if len(ns) >= len(b)):
                        continue
                    nxt[ns[-2:]] = nxt.get(ns[-2:], 0) + cnt
            states = nxt
        total += sum(c for st, c in states.items() if st[-1] != first)
    return total


_B3_KEY = 6416
_B3_TEXT = """### B3. Strings with forbidden patterns

How many strings of exactly 11 letters over {A, B, C} contain none of the substrings AA, BCB, ACB, CAC, CCC, and have a first letter different from the last letter? (A substring is a run of consecutive letters; occurrences may overlap.)

`ANSWERS["b3"]` is an integer."""


@_safe
def _grade_b3(v):
    # spec: "`ANSWERS[\"b3\"]` is an integer."
    if not _is_int(v):
        return 0.0, "b3: not an integer"
    return (1.0, "b3 ok") if v == _B3_KEY else (0.0, "b3: wrong value")


# ---------------------------------------------------------------------------------------------
# Family C: seeded service-desk export
# ---------------------------------------------------------------------------------------------

SEED = 20270314
REGIONS = ["APAC", "EU-North", "EU-West", "US-East", "US-West"]
_OFFSETS = {
    "APAC": ["+09:00", "+08:00", "+05:30"],
    "EU-North": ["+02:00", "+01:00"],
    "EU-West": ["+01:00", "+00:00"],
    "US-East": ["-05:00", "-04:00"],
    "US-West": ["-08:00", "-07:00"],
}
# o[0] always 3 closed tickets, o[1] always 2, o[2..4] free closers, o[5], o[6] role owners.
_OWNERS = {
    "APAC": ["h.nguyen", "k.tanaka", "s.iyer", "j.lee", "p.wong", "r.sato", "d.kim"],
    "EU-North": ["a.nowak", "l.berg", "m.jensen", "j.li", "t.virtanen", "e.holm", "o.larsen"],
    "EU-West": ["a.novak", "c.dubois", "p.silva", "m.okafor", "l.moreau", "r.costa", "s.murphy"],
    "US-East": ["d.carter", "k.brooks", "m.okoye", "t.rivera", "b.hughes", "n.patel", "w.grant"],
    "US-West": ["e.stone", "f.ortiz", "g.chen", "g.chan", "r.young", "l.fisher", "t.riviera"],
}
_ROLES = {   # (owner 5, owner 6)
    "APAC": ("first", "updated"),
    "EU-North": ("open", "order"),
    "EU-West": ("first", "updated"),
    "US-East": ("open", "order"),
    "US-West": ("first", "updated"),
}
_TAG_POOL = ["network", "outage", "hardware", "onboarding", "vpn", "printer", "access", "password",
             "mobile", "email", "backup", "licence", "audit", "wifi"]
_STATE_TYPES = ("opened", "closed", "reopened")
C2_DAY = _dt.date(2027, 3, 14)
C2_MISTAKES = ["local", "reopen", "updated", "sev", "order", "firstclose", "keepdup"]
C3_MISTAKES = ["reopen", "firstclose", "updated", "order", "keepdup"]
_BASE = _dt.datetime(2027, 3, 1)
_TARGET_TICKETS = 216


def _off_minutes(off):
    sign = -1 if off[0] == "-" else 1
    return sign * (int(off[1:3]) * 60 + int(off[4:6]))


def _build_corpus():
    rng = random.Random(SEED)
    tickets = []
    used = set()

    def new_id():
        while True:
            n = rng.randint(1000, 9899)
            if n not in used:
                used.add(n)
                return "T-%05d" % n

    def at(day, h, m):
        return _BASE + _dt.timedelta(days=day - 1, hours=h, minutes=m, seconds=rng.randint(0, 59))

    def off_for(region):
        return rng.choice(_OFFSETS[region])

    def ev(t, typ, sev, owner, off, key=None):
        return {"utc": t, "typ": typ, "sev": sev, "owner": owner, "off": off, "key": key}

    def add(region, evs, tags=None, pinned=True, role=""):
        if tags is None:
            tags = ",".join(sorted(rng.sample(_TAG_POOL, rng.choice([1, 2, 2, 3]))))
        t = {"id": new_id(), "region": region, "tags": tags, "events": evs, "pinned": pinned, "role": role, "dup": None}
        tickets.append(t)
        return t

    def owners(region):
        return _OWNERS[region]

    def free(region):
        return rng.choice(_OWNERS[region][2:5])

    def anyown(region):
        return rng.choice(_OWNERS[region])

    def e(region, t, typ, sev, owner, off=None, key=None):
        return ev(t, typ, sev, owner, off or off_for(region), key)

    def after(t, lo=120, hi=4000, avoid14=True):
        while True:
            x = t + _dt.timedelta(minutes=rng.randint(lo, hi))
            if avoid14 and x.date() == C2_DAY:
                continue
            return x

    def plain(region, closer, role="", updated_after_close=False, pinned=True):
        t0 = at(rng.randint(1, 26), rng.randint(0, 23), rng.randint(0, 59))
        evs = [e(region, t0, "opened", rng.randint(1, 4), anyown(region))]
        t = t0
        for _ in range(rng.choice([0, 1, 1, 2])):
            t = after(t, 60, 1500, False)
            evs.append(e(region, t, "updated", rng.randint(1, 4), anyown(region)))
        t = after(t)
        evs.append(e(region, t, "closed", rng.randint(1, 4), closer))
        if updated_after_close:
            t2 = t + _dt.timedelta(minutes=rng.randint(90, 600))
            evs.append(e(region, t2, "updated", rng.randint(1, 4), anyown(region)))
        return add(region, evs, role=role, pinned=pinned)

    # ---- C3 plants (every region) ----
    for region in REGIONS:
        o = owners(region)
        for _ in range(3):
            plain(region, o[0], "t3")
        for _ in range(2):
            plain(region, o[1], "t2")
        r5, r6 = _ROLES[region]
        for _ in range(2):
            plain(region, o[5], r5)
        if r5 == "open":     # latest closer o5, then reopened, never re-closed
            t0 = at(rng.randint(1, 20), rng.randint(0, 23), rng.randint(0, 59))
            tc = after(t0)
            tr = after(tc)
            add(region, [e(region, t0, "opened", rng.randint(1, 4), anyown(region)),
                         e(region, tc, "closed", rng.randint(1, 4), o[5]),
                         e(region, tr, "reopened", rng.randint(1, 4), anyown(region))], role="open")
        else:                # first closer o5, latest closer o[2]
            t0 = at(rng.randint(1, 18), rng.randint(0, 23), rng.randint(0, 59))
            tc = after(t0)
            tr = after(tc)
            tc2 = after(tr)
            add(region, [e(region, t0, "opened", rng.randint(1, 4), anyown(region)),
                         e(region, tc, "closed", rng.randint(1, 4), o[5]),
                         e(region, tr, "reopened", rng.randint(1, 4), anyown(region)),
                         e(region, tc2, "closed", rng.randint(1, 4), o[2])], role="first")
        if r6 == "updated":
            plain(region, o[6], "updated")
            plain(region, o[6], "updated")
            plain(region, o[6], "updated", updated_after_close=True)
        else:
            plain(region, o[6], "order")
            plain(region, o[6], "order")
            t0 = at(rng.randint(1, 24), rng.randint(0, 23), rng.randint(0, 59))
            tc = after(t0)
            # the opened line is exported after the closed line (out of order); key shifts the line only
            add(region, [e(region, t0, "opened", rng.randint(1, 4), anyown(region), key=tc + _dt.timedelta(hours=5)),
                         e(region, tc, "closed", rng.randint(1, 4), o[6])], role="order")

    # ---- C1 plants ----
    ew = owners("EU-West")
    p, q, r_ = ew[2], ew[2], ew[3]
    a = [e("EU-West", at(3, 8, 5), "opened", 2, ew[4], "+01:00"),
         e("EU-West", at(5, 10, 20), "closed", 3, q, "+01:00"),
         e("EU-West", at(7, 9, 40), "reopened", 2, ew[4], "+00:00"),
         e("EU-West", at(9, 15, 10), "closed", 2, r_, "+01:00")]
    add("EU-West", a, tags="legal-hold", role="c1")
    en = owners("EU-North")
    add("EU-North", [e("EU-North", at(4, 7, 30), "opened", 2, en[4], "+02:00"),
                     e("EU-North", at(6, 12, 45), "closed", 2, en[3], "+02:00")], tags="legal_hold", role="c1")
    ue = owners("US-East")
    add("US-East", [e("US-East", at(8, 14, 0), "opened", 3, ue[4], "-05:00"),
                    e("US-East", at(11, 19, 25), "closed", 3, ue[3], "-05:00")], tags="audit,legal-holds", role="c1")
    add("US-West", [e("US-West", at(10, 6, 0), "opened", 3, owners("US-West")[4], "-08:00"),
                    e("US-West", at(12, 22, 10), "closed", 2, owners("US-West")[3], "-08:00")],
        tags="access,legal_hold", role="c1")

    # ---- C2 plants ----
    def c2(region, steps, role):
        evs = []
        for s in steps:
            t, typ, sev, who = s[0], s[1], s[2], s[3]
            off = s[4] if len(s) > 4 and s[4] else off_for(region)
            key = s[5] if len(s) > 5 else None
            evs.append(ev(t, typ, sev, who, off, key))
        return add(region, evs, role=role)

    for i, region in enumerate(["EU-North", "US-East", "EU-West", "APAC"]):          # plain qualifiers
        c2(region, [(at(11 + (i % 2), rng.randint(1, 20), rng.randint(0, 59)), "opened", [1, 3, 2, 1][i], anyown(region)),
                    (at(14, rng.randint(10, 14), rng.randint(0, 59)), "closed", 1, free(region))], "c2-plain")
    c2("APAC", [(at(13, 5, 10), "opened", 2, anyown("APAC"), "+09:00"),
                (at(14, 19, 10), "closed", 1, free("APAC"), "+09:00")], "c2-ahead")        # local 15th, UTC 14th
    c2("APAC", [(at(13, 4, 45), "opened", 1, anyown("APAC"), "+08:00"),
                (at(14, 18, 30), "closed", 1, free("APAC"), "+08:00")], "c2-ahead")
    c2("US-West", [(at(13, 20, 0), "opened", 2, anyown("US-West"), "-08:00"),
                   (at(15, 3, 20), "closed", 1, free("US-West"), "-08:00")], "c2-behind")  # local 14th, UTC 15th
    c2("US-West", [(at(14, 3, 30), "opened", 1, anyown("US-West"), "-07:00"),
                   (at(15, 5, 5), "closed", 1, free("US-West"), "-07:00")], "c2-behind")
    for region, d_re in (("EU-North", 15), ("US-East", 16)):                            # closed then reopened
        c2(region, [(at(12, 9, 0), "opened", 2, anyown(region)),
                    (at(14, 11, 25), "closed", 1, free(region)),
                    (at(d_re, 9, 15), "reopened", 2, anyown(region))], "c2-reopen")
    for region, sv in (("EU-West", 2), ("APAC", 3)):                                    # sev changes before close
        c2(region, [(at(12, 8, 30), "opened", 1, anyown(region)),
                    (at(13, 12, 0), "updated", sv, anyown(region)),
                    (at(14, 12, 40), "closed", sv, free(region))], "c2-sev")
    c2("US-East", [(at(13, 7, 0), "opened", 2, anyown("US-East")),                      # closed twice, both sev 1
                   (at(14, 14, 0), "closed", 1, free("US-East")),
                   (at(14, 16, 0), "reopened", 1, anyown("US-East")),
                   (at(14, 20, 0), "closed", 1, free("US-East"))], "c2-twice")
    c2("EU-North", [(at(13, 7, 0), "opened", 1, anyown("EU-North")),                    # second close has sev 2
                    (at(14, 9, 10), "closed", 1, free("EU-North")),
                    (at(14, 11, 20), "reopened", 1, anyown("EU-North")),
                    (at(14, 15, 30), "closed", 2, free("EU-North"))], "c2-firstclose")
    c2("EU-West", [(at(13, 7, 0), "opened", 1, anyown("EU-West")),                      # latest close on the 17th
                   (at(14, 10, 15), "closed", 1, free("EU-West")),
                   (at(15, 8, 0), "reopened", 1, anyown("EU-West")),
                   (at(17, 9, 0), "closed", 1, free("EU-West"))], "c2-laterclose")
    c2("APAC", [(at(9, 7, 0), "opened", 2, anyown("APAC")),                             # closed earlier, closed again on the 14th
                (at(10, 9, 0), "closed", 2, free("APAC")),
                (at(12, 9, 0), "reopened", 1, anyown("APAC")),
                (at(14, 13, 0), "closed", 1, free("APAC"))], "c2-earlyclose")
    c2("US-West", [(at(12, 7, 0), "opened", 1, anyown("US-West")),                      # out of order: opened line after closed line
                   (at(14, 10, 30), "closed", 1, free("US-West"))], "c2-order")
    tickets[-1]["events"][0]["key"] = tickets[-1]["events"][1]["utc"] + _dt.timedelta(hours=6)
    c2("EU-North", [(at(13, 7, 0), "opened", 1, anyown("EU-North")),                    # out of order: earlier close listed last
                    (at(14, 8, 0), "closed", 2, free("EU-North")),
                    (at(14, 12, 0), "reopened", 1, anyown("EU-North")),
                    (at(14, 16, 0), "closed", 1, free("EU-North"))], "c2-order")
    tickets[-1]["events"][1]["key"] = tickets[-1]["events"][3]["utc"] + _dt.timedelta(hours=2)
    for region, sv in (("EU-West", 3), ("US-East", 2), ("APAC", 1)):                    # updated after the last close
        c2(region, [(at(12, 9, 0), "opened", sv, anyown(region)),
                    (at(14, rng.randint(10, 13), rng.randint(0, 59)), "closed", 1, free(region)),
                    (at(15, rng.randint(1, 8), rng.randint(0, 59)), "updated", sv, anyown(region))], "c2-updated")
    for region in ["EU-North", "US-East", "EU-West", "APAC", "US-West", "EU-North"]:    # 14th, wrong severity
        c2(region, [(at(13, 7, 0), "opened", 1, anyown(region)),
                    (at(14, rng.randint(10, 14), rng.randint(0, 59)), "closed", rng.choice([2, 3, 4]), free(region))],
           "c2-othersev")
    for day, hh, mm, region in ((13, 23, 50, "EU-West"), (15, 0, 10, "US-East"), (13, 23, 20, "APAC")):  # near the boundary
        c2(region, [(at(12, 8, 0), "opened", 1, anyown(region)),
                    (at(day, hh, mm), "closed", 1, free(region), "+00:00")], "c2-edge")
    # plain 14th decoys: a ticket opened on the 14th and still open
    for region in ("US-East", "APAC"):
        c2(region, [(at(14, 9, 0), "opened", 1, anyown(region)),
                    (at(14, 13, 0), "updated", 1, anyown(region))], "c2-open")

    # ---- C2 boundary plants (exact instants; the closing line is the only one near the day edge) ----
    def exact(day, h, m, sec):
        return _BASE + _dt.timedelta(days=day - 1, hours=h, minutes=m, seconds=sec)

    def edge(region, close_t, off, sev, role, extra=None):
        steps = [(at(rng.randint(8, 12), rng.randint(0, 23), rng.randint(0, 59)), "opened", rng.randint(1, 4), anyown(region))]
        steps += list(extra or [])
        steps.append((close_t, "closed", sev, free(region), off))
        return c2(region, steps, role)

    edge("EU-West", exact(14, 0, 0, 0), "+00:00", 1, "c2-mid-in")                  # first instant of the 14th: counts
    edge("US-East", exact(14, 0, 0, 0), "-05:00", 1, "c2-mid-in")                  # local time is the 13th
    edge("APAC", exact(14, 23, 59, 59), "+09:00", 1, "c2-last-in")                 # last second of the 14th: counts (local 15th)
    edge("EU-North", exact(14, 23, 59, 59), "+02:00", 1, "c2-last-in")
    edge("US-West", exact(14, 23, 59, 59), "-08:00", 1, "c2-last-in")              # local 14th, 15:59:59
    edge("US-West", exact(15, 0, 0, 0), "-08:00", 1, "c2-mid-out")                 # first instant of the 15th: local 14th, does not count
    edge("US-East", exact(15, 0, 0, 0), "-04:00", 1, "c2-mid-out")
    edge("EU-West", exact(15, 0, 0, 0), "+01:00", 1, "c2-mid-out")
    edge("APAC", exact(13, 23, 59, 59), "+09:00", 1, "c2-last-out")                # last second of the 13th: local 14th, does not count
    edge("APAC", exact(13, 23, 59, 59), "+05:30", 1, "c2-last-out")
    edge("EU-North", exact(13, 23, 59, 59), "+01:00", 1, "c2-last-out")
    edge("EU-West", exact(14, 12, 0, 0), "+00:00", 1, "c2-noon")                   # ordinary qualifiers with different regions
    edge("US-East", exact(14, 18, 30, 0), "-05:00", 1, "c2-noon")
    edge("EU-North", exact(14, 6, 15, 0), "+02:00", 1, "c2-noon")
    edge("US-West", exact(14, 9, 0, 0), "-07:00", 1, "c2-noon")
    edge("APAC", exact(14, 3, 5, 0), "+09:00", 1, "c2-noon")
    for region, sv in (("EU-West", 3), ("US-West", 2), ("APAC", 4)):               # opened and updated at sev 1, closed at another sev
        edge(region, exact(14, rng.randint(8, 20), rng.randint(0, 59), 5), None, sv, "c2-sevtrap",
             extra=[(at(13, 9, 0), "updated", 1, anyown(region))])
    for region in ("US-East", "EU-North", "APAC"):                                 # first close sev 1 on the 14th, final close sev 3 the same day
        c2(region, [(at(13, 6, 0), "opened", 1, anyown(region)),
                    (exact(14, 7, 0, 0), "closed", 1, free(region)),
                    (exact(14, 9, 0, 0), "reopened", 1, anyown(region)),
                    (exact(14, 17, 0, 0), "closed", 3, free(region))], "c2-lastsev")
    for region in ("EU-West", "US-West"):                                          # first close sev 3, final close sev 1 the same day
        c2(region, [(at(13, 6, 0), "opened", 2, anyown(region)),
                    (exact(14, 7, 30, 0), "closed", 3, free(region)),
                    (exact(14, 10, 0, 0), "reopened", 2, anyown(region)),
                    (exact(14, 19, 0, 0), "closed", 1, free(region))], "c2-lastsev1")
    for region, d2, hh in (("US-East", 15, 1), ("EU-North", 15, 4), ("APAC", 16, 2)):   # closed sev 1 on the 14th, closed again later
        c2(region, [(at(12, 6, 0), "opened", 1, anyown(region)),
                    (exact(14, 10, 20, 0), "closed", 1, free(region)),
                    (exact(d2, hh, 0, 0), "reopened", 1, anyown(region)),
                    (exact(d2, hh + 5, 0, 0), "closed", 1, free(region))], "c2-closedlater")
    for region in ("EU-West", "US-West"):                                          # closed sev 1 on the 14th, reopened later the same day
        c2(region, [(at(12, 6, 0), "opened", 1, anyown(region)),
                    (exact(14, 8, 10, 0), "closed", 1, free(region)),
                    (exact(14, 21, 10, 0), "reopened", 1, anyown(region))], "c2-reopen")
    for region in ("APAC", "EU-North", "US-East"):                                 # sev-1 update after the final close
        c2(region, [(at(12, 6, 0), "opened", 3, anyown(region)),
                    (exact(14, 11, 40, 0), "closed", 3, free(region)),
                    (exact(14, 15, 0, 0), "updated", 1, anyown(region))], "c2-updsev")
    c2("US-East", [(at(12, 7, 0), "opened", 1, anyown("US-East")),                  # out of order: opened line exported after the close line
                   (exact(14, 13, 5, 0), "closed", 1, free("US-East"))], "c2-order")
    tickets[-1]["events"][0]["key"] = tickets[-1]["events"][1]["utc"] + _dt.timedelta(hours=3)
    c2("EU-West", [(at(12, 7, 0), "opened", 1, anyown("EU-West")),                  # out of order: final close line exported before the reopen line
                   (exact(14, 5, 0, 0), "closed", 2, free("EU-West")),
                   (exact(14, 8, 0, 0), "reopened", 1, anyown("EU-West")),
                   (exact(14, 14, 0, 0), "closed", 1, free("EU-West"))], "c2-order")
    tickets[-1]["events"][3]["key"] = tickets[-1]["events"][2]["utc"] - _dt.timedelta(hours=1)
    c2("APAC", [(at(12, 7, 0), "opened", 1, anyown("APAC")),
                (exact(14, 4, 0, 0), "closed", 1, free("APAC")),
                (exact(14, 8, 0, 0), "reopened", 1, anyown("APAC")),
                (exact(14, 14, 0, 0), "closed", 1, free("APAC"))], "c2-order")
    tickets[-1]["events"][3]["key"] = tickets[-1]["events"][2]["utc"] - _dt.timedelta(hours=1)

    # ---- noise ----
    while len(tickets) < _TARGET_TICKETS:
        region = rng.choice(REGIONS)
        kind = rng.choice(["closed", "closed", "closed", "open", "reopen", "twice", "closed-upd"])
        t0 = at(rng.randint(1, 28), rng.randint(0, 23), rng.randint(0, 59))
        evs = [e(region, t0, "opened", rng.randint(1, 4), anyown(region))]
        t = t0
        for _ in range(rng.choice([1, 2, 2, 3, 4])):
            t = after(t, 60, 1500, False)
            evs.append(e(region, t, "updated", rng.randint(1, 4), anyown(region)))
        if kind != "open":
            t = after(t)
            evs.append(e(region, t, "closed", rng.randint(1, 4), free(region)))
            if kind == "reopen":
                t = after(t, 120, 3000, False)
                evs.append(e(region, t, "reopened", rng.randint(1, 4), anyown(region)))
            elif kind == "twice":
                t = after(t, 120, 3000, False)
                evs.append(e(region, t, "reopened", rng.randint(1, 4), anyown(region)))
                t = after(t)
                evs.append(e(region, t, "closed", rng.randint(1, 4), free(region)))
            elif kind == "closed-upd":
                t = t + _dt.timedelta(minutes=rng.randint(60, 900))
                evs.append(e(region, t, "updated", rng.randint(1, 4), anyown(region)))
        add(region, evs, pinned=False, role="noise")

    # ---- merged duplicates (C2 and C3): tickets that look like qualifiers but are listed as duplicates ----
    for region, hh in (("EU-North", 9), ("US-East", 15), ("EU-West", 11), ("APAC", 7), ("US-West", 18), ("APAC", 12)):
        c2(region, [(at(13, 6, 30), "opened", 1, anyown(region)),
                    (exact(14, hh, rng.randint(0, 59), rng.randint(0, 59)), "closed", 1, free(region), "+00:00")], "c2-dup")
        tickets[-1]["dup"] = "planted"
    for region in REGIONS:                       # an owner with 2 real closes gets a 3rd that is a duplicate
        plain(region, owners(region)[1], "t2-dup")
        tickets[-1]["dup"] = "planted"
    keepers = [t for t in tickets if t["dup"] is None and not t["pinned"]]
    for t in rng.sample(keepers, 10):             # noise tickets merged away
        t["dup"] = "noise"
    for t in tickets:
        if t["dup"]:
            pool = [u for u in tickets if u["region"] == t["region"] and u["dup"] is None and u is not t]
            t["orig"] = rng.choice(pool)["id"]
    links = ["%s -> %s" % (t["id"], t["orig"]) for t in tickets if t["dup"]]
    rng.shuffle(links)

    # ---- export order: time order with displaced noise lines ----
    allev = []
    for tk in tickets:
        for x in tk["events"]:
            x["tid"] = tk["id"]
            x["region"] = tk["region"]
            x["local"] = x["utc"] + _dt.timedelta(minutes=_off_minutes(x["off"]))
            if x["key"] is None:
                x["key"] = x["utc"]
            allev.append((tk, x))
    noise = [(tk, x) for tk, x in allev if not tk["pinned"] and x["key"] == x["utc"]]
    displaced = rng.sample(range(len(noise)), min(len(noise), max(1, int(len(allev) * 0.09))))
    for idx in displaced:
        x = noise[idx][1]
        x["key"] = x["utc"] + _dt.timedelta(hours=rng.choice([-1, 1]) * rng.randint(4, 48))
    allev.sort(key=lambda p: (p[1]["key"], p[0]["id"], p[1]["utc"]))
    for n, (tk, x) in enumerate(allev):
        x["line"] = n
    lines = []
    for tk, x in allev:
        lines.append("%s | %s%s | %s | sev=%d | %s | %s | %s" % (
            tk["id"], x["local"].strftime("%Y-%m-%dT%H:%M:%S"), x["off"], tk["region"], x["sev"], x["typ"],
            x["owner"], tk["tags"]))
    return {"tickets": tickets, "lines": lines, "displaced": len(displaced), "links": links}


_C = _build_corpus()


def _solve_ticket(tk, flags):
    """Return (final_closed, closing_event_or_None, events_in_use) under the modelled mistakes in flags."""
    evs = tk["events"]
    keyf = (lambda x: x["line"]) if "order" in flags else (lambda x: x["utc"])
    s = sorted(evs, key=keyf)
    seq = s if "updated" in flags else [x for x in s if x["typ"] in _STATE_TYPES]
    final = seq[-1]["typ"] if seq else None
    closes = [x for x in s if x["typ"] == "closed"]
    ce = None
    if closes:
        ce = closes[0] if "firstclose" in flags else closes[-1]
    closed = (final == "closed") or ("reopen" in flags and ce is not None)
    return closed, ce, s


def _c2_solve(tickets, flags=frozenset()):
    out = set()
    for tk in tickets:
        if tk["dup"] and "keepdup" not in flags:
            continue
        closed, ce, s = _solve_ticket(tk, flags)
        if not closed or ce is None:
            continue
        day = ce["local"].date() if "local" in flags else ce["utc"].date()
        if day != C2_DAY:
            continue
        ok = any(x["sev"] == 1 for x in s) if "sev" in flags else ce["sev"] == 1
        if ok:
            out.add(tk["id"])
    return sorted(out)


def _c3_solve(tickets, flags=frozenset()):
    cnt = {}
    for tk in tickets:
        if tk["dup"] and "keepdup" not in flags:
            continue
        closed, ce, s = _solve_ticket(tk, flags)
        if closed and ce is not None:
            cnt[(tk["region"], ce["owner"])] = cnt.get((tk["region"], ce["owner"]), 0) + 1
    res = dict((r, []) for r in REGIONS)
    for (r, o), c in cnt.items():
        if c >= 3:
            res[r].append(o)
    for r in res:
        res[r].sort()
    return res, cnt


def _c1_solve(tickets):
    hits = [tk for tk in tickets if "legal-hold" in tk["tags"].split(",")]
    assert len(hits) == 1
    closed, ce, s = _solve_ticket(hits[0], frozenset())
    return ce["owner"], hits[0]


def _c1_alt(tickets):
    tk = _c1_solve(tickets)[1]
    closes = sorted([x for x in tk["events"] if x["typ"] == "closed"], key=lambda x: x["utc"])
    first = closes[0]["owner"]
    decoy = [t for t in tickets if t["tags"].endswith("legal_hold") and t["region"] == "EU-North"][0]
    return first, [x for x in decoy["events"] if x["typ"] == "closed"][0]["owner"]


_C1_KEY, _C1_TICKET = _c1_solve(_C["tickets"])
_C1_W1, _C1_W2 = _c1_alt(_C["tickets"])
_C2_KEY = _c2_solve(_C["tickets"])
_C3_KEY, _C3_COUNTS = _c3_solve(_C["tickets"])


def _mistake_value(solver, name, tickets):
    r = solver(tickets, frozenset([name]))
    return r[0] if isinstance(r, tuple) else r


_C2_WRONG = {"w1": _mistake_value(_c2_solve, "local", _C["tickets"]),
             "w2": _mistake_value(_c2_solve, "reopen", _C["tickets"]),
             "w3": _mistake_value(_c2_solve, "updated", _C["tickets"]),
             "w4": _mistake_value(_c2_solve, "keepdup", _C["tickets"])}
_C3_WRONG = {"w1": _mistake_value(_c3_solve, "reopen", _C["tickets"]),
             "w2": _mistake_value(_c3_solve, "firstclose", _C["tickets"]),
             "w3": _mistake_value(_c3_solve, "updated", _C["tickets"]),
             "w4": _mistake_value(_c3_solve, "keepdup", _C["tickets"])}

_C_DICT = """## Service desk export (tasks C1 to C3)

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

Export (%d event lines):

```
%s
```

Merged duplicates (%d lines):

```
%s
```
"""

_C1_TEXT = "### C1. One ticket\n\nWho is the closer of the only ticket tagged `legal-hold`?\n\n`ANSWERS[\"c1\"]` is the owner string, for example `\"x.surname\"`."
_C2_TEXT = "### C2. Severity-1 closes on one day\n\nList the IDs of all tickets whose final state is closed and whose latest closing event is on UTC day 2027-03-14 with sev=1 on that closing event.\n\n`ANSWERS[\"c2\"]` is a sorted list of ID strings, for example `[\"T-00001\", \"T-00002\"]`."
_C3_TEXT = "### C3. Closers per region\n\nFor each region, list the owners who are the closer of at least 3 tickets whose final state is closed.\n\n`ANSWERS[\"c3\"]` is a dict with all five regions as keys (APAC, EU-North, EU-West, US-East, US-West); each value is a sorted list of owner names, empty if there are none."

CORPUS_TEXT = "\n".join(_C["lines"])


@_safe
def _grade_c1(v):
    # spec: "Who is the closer of the only ticket tagged `legal-hold`?" (owner string)
    if not isinstance(v, str):
        return 0.0, "c1: not a string"
    return (1.0, "c1 ok") if v.strip() == _C1_KEY else (0.0, "c1: wrong owner")


def _make_c2_grade(key):
    ks = set(key)

    @_safe
    def grade(v):
        # spec: "List the IDs of all tickets ... `ANSWERS[\"c2\"]` is a sorted list of ID strings" (graded as a set)
        if not isinstance(v, (list, tuple)) or not all(isinstance(x, str) for x in v):
            return 0.0, "c2: not a list of strings"
        vs = set(x.strip() for x in v)
        if vs == ks:
            return 1.0, "c2 ok"
        union = ks | vs
        inter = ks & vs
        return len(inter) / float(len(union)), "c2: %d right, %d missing, %d extra" % (
            len(inter), len(ks - vs), len(vs - ks))
    return grade


_grade_c2 = _make_c2_grade(_C2_KEY)


@_safe
def _grade_c3(v):
    # spec: "a dict with all five regions as keys" and "each value is a sorted list of owner names"
    if not isinstance(v, dict):
        return 0.0, "c3: not a dict"
    right, bad = 0, []
    for r in REGIONS:
        x = v.get(r)
        if isinstance(x, (list, tuple)) and all(isinstance(i, str) for i in x) \
                and sorted(i.strip() for i in x) == _C3_KEY[r]:
            right += 1
        else:
            bad.append(r)
    if right == 5:
        return 1.0, "c3 ok"
    return right / 5.0, "c3: wrong regions: %s" % ", ".join(bad)


# --- independent parser (check C5): works from the rendered text only ----------------------------

_LINE_RE = re.compile(r"^(T-\d{5}) \| (\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)([+-])(\d\d):(\d\d) \| ([A-Za-z-]+) "
                      r"\| sev=(\d) \| (\w+) \| ([a-z.]+) \| (\S+)$")


def _reparse(text, links_text=""):
    """Independent solver: epoch arithmetic with calendar.timegm, plain dict-of-lists, no shared code."""
    by = {}
    dups = set(ln.split(" -> ")[0] for ln in links_text.split("\n") if " -> " in ln)
    for ln, raw in enumerate(text.split("\n")):
        m = _LINE_RE.match(raw)
        if not m:
            continue
        tid, y, mo, d, hh, mi, ss, sg, oh, om, reg, sev, st, own, tags = m.groups()
        ep = calendar.timegm((int(y), int(mo), int(d), int(hh), int(mi), int(ss), 0, 0, 0))
        ep -= (1 if sg == "+" else -1) * (int(oh) * 3600 + int(om) * 60)
        by.setdefault(tid, []).append((ep, ln, st, int(sev), own, reg, tags.split(",")))
    out = {"lines": sum(len(v) for v in by.values()), "tickets": len(by)}
    day0 = calendar.timegm((2027, 3, 14, 0, 0, 0, 0, 0, 0))
    c2, cnt, hold = [], {}, []
    for tid, rows in by.items():
        if tid in dups:
            continue
        rows.sort()
        assert len(set(r[0] for r in rows)) == len(rows), "shared instant in " + tid
        state = None
        for r in rows:
            if r[2] == "opened" or r[2] == "reopened":
                state = "open"
            elif r[2] == "closed":
                state = "closed"
        closes = [r for r in rows if r[2] == "closed"]
        if any("legal-hold" in r[6] for r in rows):
            hold.append((tid, closes[-1][4]))
        if state != "closed":
            continue
        last = closes[-1]
        if day0 <= last[0] < day0 + 86400 and last[3] == 1:
            c2.append(tid)
        k = (last[5], last[4])
        cnt[k] = cnt.get(k, 0) + 1
    out["c1"] = hold
    out["c2"] = sorted(c2)
    c3 = dict((r, []) for r in REGIONS)
    for (r, o), c in cnt.items():
        if c >= 3:
            c3[r].append(o)
    out["c3"] = dict((r, sorted(v)) for r, v in c3.items())
    return out


# ---------------------------------------------------------------------------------------------
# Family D
# ---------------------------------------------------------------------------------------------

def _lines_of(s):
    return [x.rstrip() for x in s.strip("\n").split("\n")]


def _is_prime(n):
    if n < 2:
        return False
    i = 2
    while i * i <= n:
        if n % i == 0:
            return False
        i += 1
    return True


# --- D1 -------------------------------------------------------------------------------------

_D1_TEXT = """### D1. Release note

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
10. The Added line contains `--dry-run`, the Fixed line contains `BOM`, the Improved line contains `31%`, and the Removed line contains `3.7`."""


def _d1_items(s):
    L = _lines_of(s)
    res = []

    def put(name, ok):
        res.append((name, bool(ok)))

    # spec: "Exactly 6 lines."
    put("1 six lines", len(L) == 6)
    head = L[0] if L else ""
    pre = "Release v2.14.0: "
    words = head[len(pre):].split() if head.startswith(pre) else []
    # spec: "Line 1 is `Release v2.14.0: ` followed by a headline of 2 to 6 words. Every word ... starts with a capital letter A-Z."
    put("2 headline", head.startswith(pre) and 2 <= len(words) <= 6 and all("A" <= w[0] <= "Z" for w in words))
    bl = L[1:5] if len(L) >= 5 else []
    first = []
    for b in bl:
        m = re.match(r"- (Added|Fixed|Improved|Removed)\b", b)
        first.append(m.group(1) if m else None)
    # spec: "Lines 2 to 5 each start with `- ` followed by one of the words Added, Fixed, Improved, Removed (each used once)."
    put("3 bullet starts", len(bl) == 4 and sorted(x or "" for x in first) == ["Added", "Fixed", "Improved", "Removed"])
    # spec: "The four bullets are in alphabetical order of that first word."
    put("4 bullet order", first == ["Added", "Fixed", "Improved", "Removed"])
    # spec: "Each bullet line, counting its `- `, is at most 72 characters."
    put("5 bullet length", len(bl) == 4 and all(len(b) <= 72 for b in bl))
    t = "\n".join(L)
    # spec: "`v2.14.0` appears exactly once in the whole text."
    put("6 version once", t.count("v2.14.0") == 1)
    # spec: "`31%` appears exactly once in the whole text."
    put("7 31% once", t.count("31%") == 1)
    # spec: "The whole words very, simply and just do not appear in any letter case. There is no `*` and no backtick."
    put("8 banned", not re.search(r"\b(very|simply|just)\b", t, re.I) and "*" not in t and "`" not in t)
    # spec: "Line 6 is exactly `Signed-off-by: release-bot`."
    put("9 sign-off", len(L) == 6 and L[5] == "Signed-off-by: release-bot")
    # spec: "The Added line contains `--dry-run`, the Fixed line contains `BOM`, the Improved line contains `31%`, and the Removed line contains `3.7`."
    need = {"Added": "--dry-run", "Fixed": "BOM", "Improved": "31%", "Removed": "3.7"}
    ok = True
    for b in bl:
        m = re.match(r"- (Added|Fixed|Improved|Removed)\b", b)
        if m and need[m.group(1)] not in b:
            ok = False
        if not m:
            ok = False
    put("10 contents", ok and len(bl) == 4)
    return res


def _mk_d_grade(name, items_fn):
    @_safe
    def grade(v):
        if not isinstance(v, str):
            return 0.0, "%s: not a string" % name
        res = items_fn(v)
        bad = [n for n, ok in res if not ok]
        if not bad:
            return 1.0, "%s ok" % name
        return (len(res) - len(bad)) / float(len(res)), "%s: failed items: %s" % (name, "; ".join(bad))
    return grade


_grade_d1 = _mk_d_grade("d1", _d1_items)

_D1_REF = """
Release v2.14.0: Faster Startup And Safer CSV
- Added the --dry-run flag
- Fixed a crash on CSV files with a BOM
- Improved startup time by 31%
- Removed Python 3.7 support
Signed-off-by: release-bot
"""
_D1_W1 = """
Release v2.14.0: Faster Startup And Safer CSV
- Fixed a crash on CSV files with a BOM
- Added the --dry-run flag
- Removed Python 3.7 support
- Improved startup time by 31%
Signed-off-by: release-bot
"""
_D1_W2 = """
Release v2.14.0: Faster Startup And Safer CSV
- Added the --dry-run flag
- Fixed a crash on CSV files with a BOM
- Improved startup time by 31%
- Removed Python 3.7 support in v2.14.0
Signed-off-by: release-bot
"""
_D1_W3 = _D1_REF.replace("Improved startup time by 31%", "Improved startup time")


# --- D2 -------------------------------------------------------------------------------------

def _d2_text(n, lo, hi, total):
    return """### D2. JSON with rule precedence

`ANSWERS["d2"]` is a string holding a JSON array of exactly %d objects (standard JSON: double quotes, no comments, no text outside the array). Each object has exactly the keys `id`, `title`, `slug`, `words`, in that order. `id` and `words` are JSON integers. Letters means A-Z and a-z only. When two rules conflict, the higher-numbered rule wins.

1. The `id` values are distinct prime numbers between %d and %d inclusive, strictly increasing through the array.
2. Each `title` has exactly 3 words, made of letters only, separated by single spaces.
3. `slug` is the title in lower case with the spaces replaced by hyphens.
4. `words` is the number of words in the title.
5. No title contains the letter e or E.
6. No word appears in more than one title (compare in lower case). A word may repeat inside one title.
7. The titles are in case-insensitive alphabetical order through the array.
8. The sum of the `words` values is %d.
9. The last title has exactly 5 words.""" % (n, lo, hi, total)


def _d2_items_factory(n, lo, hi, total):
    def items(s):
        res = []

        def put(name, ok):
            res.append((name, bool(ok)))

        try:
            arr = json.loads(s.strip())
        except ValueError:
            arr = None
        # spec: "a string holding a JSON array of exactly 8 objects (standard JSON: double quotes, no comments, no text outside the array)"
        okarr = isinstance(arr, list) and len(arr) == n and all(isinstance(x, dict) for x in arr)
        put("json array", okarr)
        if not okarr:
            for nm in ("keys", "1 ids", "2 titles", "3 slug", "4 words", "5 no e", "6 unique words", "7 order",
                       "8 sum", "9 last title"):
                put(nm, False)
            return res
        # spec: "Each object has exactly the keys id, title, slug, words, in that order."
        put("keys", all(list(x.keys()) == ["id", "title", "slug", "words"] for x in arr))
        ids = [x.get("id") for x in arr]
        # spec: "1. The `id` values are distinct prime numbers between 100 and 150 inclusive, strictly increasing through the array."
        put("1 ids", all(_is_int(i) and lo <= i <= hi and _is_prime(i) for i in ids)
            and all(ids[k] < ids[k + 1] for k in range(len(ids) - 1)))
        titles = [x.get("title") for x in arr]
        tok = all(isinstance(t, str) and re.fullmatch(r"[A-Za-z]+( [A-Za-z]+)*", t) for t in titles)
        wc = [len(t.split(" ")) if isinstance(t, str) else -1 for t in titles]
        # spec: "2. Each title has exactly 3 words ..." (rule 9 overrides it for the last title)
        put("2 titles", tok and all(c == 3 for c in wc[:-1]))
        # spec: "3. slug is the title in lower case with the spaces replaced by hyphens."
        put("3 slug", all(isinstance(x.get("title"), str) and x.get("slug") == x["title"].lower().replace(" ", "-")
                          for x in arr))
        # spec: "4. words is the number of words in the title."
        put("4 words", all(_is_int(x.get("words")) and x.get("words") == c for x, c in zip(arr, wc)))
        # spec: "5. No title contains the letter e or E."
        put("5 no e", all(isinstance(t, str) and "e" not in t.lower() for t in titles))
        seen, dup = set(), False
        for t in titles:
            for w in set(t.lower().split(" ")) if isinstance(t, str) else []:
                if w in seen:
                    dup = True
                seen.add(w)
        # spec: "6. No word appears in more than one title (compare in lower case)."
        put("6 unique words", not dup)
        low = [t.lower() if isinstance(t, str) else "" for t in titles]
        # spec: "7. The titles are in case-insensitive alphabetical order through the array."
        put("7 order", all(low[k] <= low[k + 1] for k in range(len(low) - 1)))
        # spec: "8. The sum of the `words` values is 26."
        put("8 sum", all(_is_int(x.get("words")) for x in arr) and sum(x["words"] for x in arr) == total)
        # spec: "9. The last title has exactly 5 words."
        put("9 last title", wc[-1] == 5)
        return res
    return items


_D2_WORDS = ["Arid Dust Mills", "Bright Moon Light", "Cold Iron Docks", "Gold Oak Hills", "Pink Stars Fall",
             "Slow Winds Carry Dim Autumn"]
_D2H_WORDS = ["Arid Dust Mills", "Bright Moon Light", "Cold Iron Docks", "Dry Salt Ponds", "Gold Oak Hills",
              "Pink Stars Fall", "Rough Sandy Roads", "Slow Winds Carry Dim Autumn"]


def _d2_json(titles, ids):
    return json.dumps([{"id": i, "title": t, "slug": t.lower().replace(" ", "-"), "words": len(t.split(" "))}
                       for i, t in zip(ids, titles)])


_D2_IDS = [101, 113, 131, 149, 167, 193]
_D2H_IDS = [101, 103, 107, 109, 113, 127, 131, 149]
_d2_items = _d2_items_factory(6, 100, 200, 20)
_d2h_items = _d2_items_factory(8, 100, 150, 26)
_grade_d2 = _mk_d_grade("d2", _d2_items)
_grade_d2h = _mk_d_grade("d2", _d2h_items)
_D2_REF = _d2_json(_D2_WORDS, _D2_IDS)
_D2H_REF = _d2_json(_D2H_WORDS, _D2H_IDS)


def _d2_wrong():
    allthree = [t if i < 5 else "Slow Winds Carry" for i, t in enumerate(_D2_WORDS)]
    return {
        "w1": _d2_json(allthree, _D2_IDS),                                   # all titles 3 words: fails 8 and 9
        "w2": _d2_json(_D2_WORDS, [101, 113, 143, 149, 167, 193]),            # 143 = 11 x 13: fails 1
        "w3": _d2_json(["Arid Dust Mills", "Bright Moon Light", "Cold Iron Docks", "Gold Oak Hills",
                        "Pink Stars Fall", "Slow Winds Carry Dim Autumn Leaves"], _D2_IDS).replace('"words": 6', '"words": 5'),
        "w4": _D2_REF.replace("Arid Dust Mills", "Arid Dust Hills"),        # word Hills used twice: fails 6 (slug also wrong)
    }


def _d2h_wrong():
    allthree = [t if i < 7 else "Slow Winds Carry" for i, t in enumerate(_D2H_WORDS)]
    return {
        "w1": _d2_json(allthree, _D2H_IDS),
        "w2": _d2_json(_D2H_WORDS, [101, 103, 107, 109, 113, 127, 133, 149]),  # 133 = 7 x 19
        "w3": _d2_json(_D2H_WORDS, [101, 103, 107, 109, 113, 127, 151, 157]),  # primes above the upper bound
    }


_D2N_TEXT = """### D2. JSON with rule precedence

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
11. The last title has exactly 5 words."""

_D2N_N = 10


def _digit_sum(n):
    return sum(int(c) for c in str(n))


def _d2n_items(s):
    res = []

    def put(name, ok):
        res.append((name, bool(ok)))

    names = ("keys", "1 ids", "2 gaps", "3 titles", "4 slug", "5 words", "6 no a or e", "7 unique words", "8 order",
             "9 first words", "10 sum", "11 last title")
    try:
        arr = json.loads(s.strip())
    except ValueError:
        arr = None
    # spec: "a string holding a JSON array of exactly 10 objects (standard JSON: double quotes, no comments, no text outside the array)"
    okarr = isinstance(arr, list) and len(arr) == _D2N_N and all(isinstance(x, dict) for x in arr)
    put("json array", okarr)
    if not okarr:
        for nm in names:
            put(nm, False)
        return res
    # spec: "Each object has exactly the keys `id`, `title`, `slug`, `words`, in that order."
    put("keys", all(list(x.keys()) == ["id", "title", "slug", "words"] for x in arr))
    ids = [x.get("id") for x in arr]
    # spec: "1. The `id` values are distinct prime numbers between 100 and 200 inclusive, strictly increasing through the array, and the sum of the decimal digits of each `id` is also a prime number"
    put("1 ids", all(_is_int(i) and 100 <= i <= 200 and _is_prime(i) and _is_prime(_digit_sum(i)) for i in ids)
        and all(ids[k] < ids[k + 1] for k in range(len(ids) - 1)))
    # spec: "2. Two consecutive `id` values differ by at least 6."
    put("2 gaps", all(_is_int(i) for i in ids) and all(ids[k + 1] - ids[k] >= 6 for k in range(len(ids) - 1)))
    titles = [x.get("title") for x in arr]
    tok = all(isinstance(t, str) and re.fullmatch(r"[A-Za-z]+( [A-Za-z]+)*", t) for t in titles)
    wc = [len(t.split(" ")) if isinstance(t, str) else -1 for t in titles]
    # spec: "3. Each `title` has exactly 3 words, made of letters only, separated by single spaces." (rule 11 overrides it for the last title)
    put("3 titles", tok and all(c == 3 for c in wc[:-1]))
    # spec: "4. `slug` is the title in lower case with the spaces replaced by hyphens."
    put("4 slug", all(isinstance(x.get("title"), str) and x.get("slug") == x["title"].lower().replace(" ", "-") for x in arr))
    # spec: "5. `words` is the number of words in the title."
    put("5 words", all(_is_int(x.get("words")) and x.get("words") == c for x, c in zip(arr, wc)))
    # spec: "6. No title contains the letter a or e (either case)."
    put("6 no a or e", all(isinstance(t, str) and "e" not in t.lower() and "a" not in t.lower() for t in titles))
    seen, dup = set(), False
    for t in titles:
        for w in set(t.lower().split(" ")) if isinstance(t, str) else []:
            if w in seen:
                dup = True
            seen.add(w)
    # spec: "7. No word appears in more than one title (compare in lower case)."
    put("7 unique words", not dup)
    low = [t.lower() if isinstance(t, str) else "" for t in titles]
    # spec: "8. The titles are in case-insensitive alphabetical order through the array."
    put("8 order", all(low[k] <= low[k + 1] for k in range(len(low) - 1)))
    # spec: "9. The first word of the title at position k of the array (counting from 1) has exactly 3 + (k mod 3) letters."
    put("9 first words", all(isinstance(t, str) and len(t.split(" ")[0]) == 3 + ((k + 1) % 3) for k, t in enumerate(titles)))
    # spec: "10. The sum of the `words` values is 32."
    put("10 sum", all(_is_int(x.get("words")) for x in arr) and sum(x["words"] for x in arr) == 32)
    # spec: "11. The last title has exactly 5 words."
    put("11 last title", wc[-1] == 5)
    return res


_grade_d2n = _mk_d_grade("d2", _d2n_items)
_D2N_WORDS = ["Bold Hills Silk", "Crisp Fog Wind", "Dim Lot Joy", "Fork Onyx Moon", "Frost Noisy Hull", "Gun Pop Tusk",
              "Iron Coin Dusk", "Lunch Blunt Stork", "Mix Rush Jury", "Pond Unit Vivid Month Grim"]
_D2N_IDS = [101, 113, 131, 137, 151, 157, 173, 179, 191, 197]
_D2N_REF = _d2_json(_D2N_WORDS, _D2N_IDS)


def _d2n_wrong():
    allthree = [t if i < 9 else "Pond Unit Vivid" for i, t in enumerate(_D2N_WORDS)]
    dup = list(_D2N_WORDS)
    dup[2] = "Dim Lot Hills"            # Hills is also in title 1
    bad_a = list(_D2N_WORDS)
    bad_a[5] = "Gun Pad Tusk"            # the letter a
    return {
        "w1": _d2_json(allthree, _D2N_IDS),                                                   # fails 10 and 11
        "w2": _d2_json(_D2N_WORDS, [101, 113, 131, 143, 151, 157, 173, 179, 191, 197]),         # 143 = 11 x 13: fails 1
        "w3": _d2_json(_D2N_WORDS, [101, 113, 131, 137, 139, 151, 157, 173, 179, 191]),         # 137, 139 are 2 apart: fails 2
        "w4": _d2_json(bad_a, _D2N_IDS),                                                      # fails 6
        "w5": _d2_json(dup, _D2N_IDS),                                                        # fails 7
    }


# --- D3 -------------------------------------------------------------------------------------

_D3_TEXT = """### D3. Acrostic with exact counts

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
12. Exactly 5 words of the whole text have exactly 2 letters (A-Z and a-z)."""


def _wl(w):
    return sum(1 for c in w if ("a" <= c <= "z") or ("A" <= c <= "Z"))


def _d3_items(s):
    L = _lines_of(s)
    res = []

    def put(name, ok):
        res.append((name, bool(ok)))

    # spec: "exactly 6 lines" and "1. The first letters of the 6 lines ... spell TOKENS (any letter case)."
    put("1 acrostic", len(L) == 6 and "".join(x[:1] for x in L).upper() == "TOKENS")
    wl = [x.split() for x in L]
    # spec: "2. Line i (counting from 1) has exactly i + 3 words"
    put("2 word counts", len(L) == 6 and all(len(w) == i + 4 for i, w in enumerate(wl)))
    allw = [re.sub(r"[,.]", "", w).lower() for ws in wl for w in ws]
    # spec: "3. No word appears twice anywhere in the text (compare in lower case, ignoring commas and periods)."
    put("3 no repeats", len(allw) == len(set(allw)))
    t = "\n".join(L)
    # spec: "4. Every line ends with a period, and there is no other period in the text."
    put("4 periods", len(L) == 6 and all(x.endswith(".") for x in L) and t.count(".") == 6)
    # spec: "5. There are exactly 3 commas in the whole text, and all of them are on line 5."
    put("5 commas", len(L) == 6 and t.count(",") == 3 and L[4].count(",") == 3)
    n = _wl(t)
    # spec: "6. The total number of letters A-Z and a-z in the whole text is between 150 and 155 inclusive."
    put("6 letters", 150 <= n <= 155)
    # spec: "7. The word "budget" (any letter case) appears exactly once, on line 3."
    put("7 budget", allw.count("budget") == 1 and len(L) == 6 and "budget" in [re.sub(r"[,.]", "", w).lower() for w in wl[2]])
    # spec: "8. The text contains no characters other than letters, spaces, newlines, commas, periods, apostrophes and hyphens."
    put("8 characters", re.fullmatch(r"[A-Za-z ,.'\n-]*", t) is not None)
    # spec: "9. Look at the last word of each line (without its period) ... each of these counts is greater than the count of the line before it."
    lastn = [_wl(w[-1]) if w else 0 for w in wl]
    put("9 last words", len(L) == 6 and all(lastn[i] < lastn[i + 1] for i in range(5)))
    # spec: "10. The first word of line i has exactly i + 1 letters (A-Z and a-z)."
    put("10 first words", len(L) == 6 and all(w and _wl(w[0]) == i + 2 for i, w in enumerate(wl)))
    # spec: "11. The last letters of the last words of the 6 lines (before the period) are 6 different letters (compare in lower case)."
    ends = [[c.lower() for c in w[-1] if c.isalpha()][-1:] for w in wl if w]
    put("11 last letters", len(L) == 6 and all(len(e) == 1 for e in ends) and len(set(e[0] for e in ends)) == 6)
    # spec: "12. Exactly 5 words of the whole text have exactly 2 letters (A-Z and a-z)."
    put("12 two-letter words", sum(1 for ws in wl for w in ws if _wl(w) == 2) == 5)
    return res


_grade_d3 = _mk_d_grade("d3", _d3_items)

_D3_REF = """
To all who see.
One of them can sing.
Kids often cut our budget bills.
Eight tall men stood beside this garden.
Nobody knew why, how, or if, they worried.
Sailing was fun for him and you in daylight.
"""
_D3_W1 = _D3_REF.replace("Eight tall men", "Eight enormous men")                  # 6: too many letters
_D3_W2 = _D3_REF.replace("cut our budget", "cut all budget")                      # 3: all is repeated
_D3_W3 = _D3_REF.replace("they worried", "they wished")                           # 9: last words 6, 6
_D3_W4 = _D3_REF.replace("One of", "Over of")                                     # 10: first word of line 2 has 4 letters
_D3_W5 = _D3_REF.replace("can sing", "can hogs")                                  # 11: two lines end in s


# ---------------------------------------------------------------------------------------------
# Public tables
# ---------------------------------------------------------------------------------------------

_D_NOTE = ("String answers are compared after removing leading and trailing newlines and the spaces at the end of each line: "
           "do not indent the text inside the triple quotes.")

FORMAT_ANSWERS = {
    "b1": '"b1": "0.00",',
    "b2": '"b2": {"billing": ["YYYY-MM-DD", ...], "due": ["YYYY-MM-DD", ...], "empty_months": ["YYYY-MM", ...], "business_days": 0},',
    "b3": '"b3": 0,',
    "c1": '"c1": "x.surname",',
    "c2": '"c2": ["T-00000", ...],',
    "c3": '"c3": {"APAC": ["x.surname", ...], "EU-North": [], "EU-West": [], "US-East": [], "US-West": []},',
    "d1": '"d1": """...""",',
    "d2": '"d2": """[...]""",',
    "d3": '"d3": """...""",',
    "d_note": _D_NOTE,
}

PROMPT = {
    "B1": _B1_TEXT,
    "B2": _B2N_TEXT,
    "B3": _B3_TEXT,
    "C1": _C_DICT % (len(_C["lines"]), CORPUS_TEXT, len(_C["links"]), "\n".join(_C["links"])) + "\n" + _C1_TEXT,
    "C2": _C2_TEXT,
    "C3": _C3_TEXT,
    "D1": _D1_TEXT,
    "D2": _D2N_TEXT,
    "D3": _D3_TEXT,
}

REF = {
    "B1": "2.25",
    "B2": dict((k, list(v) if isinstance(v, list) else v) for k, v in _B2N_KEY.items()),
    "B3": _B3_KEY,
    "C1": _C1_KEY,
    "C2": list(_C2_KEY),
    "C3": dict((r, list(v)) for r, v in _C3_KEY.items()),
    "D1": _D1_REF,
    "D2": _D2N_REF,
    "D3": _D3_REF,
}

GRADE = {"B1": _grade_b1, "B2": _grade_b2n, "B3": _grade_b3, "C1": _grade_c1, "C2": _grade_c2, "C3": _grade_c3,
         "D1": _grade_d1, "D2": _grade_d2n, "D3": _grade_d3}

WRONG = {
    "B1": {"w1": "1.80", "w2": "2.10", "w3": "1.95", "w4": "2.15"},
    "B2": _b2n_wrong(),
    "B3": {"w1": 2920, "w2": 9652, "w3": 11179, "w4": 14081, "w5": _b3_brute(ends_differ=False, ends_same=True)},
    "C1": {"w1": _C1_W1, "w2": _C1_W2},
    "C2": _C2_WRONG,
    "C3": _C3_WRONG,
    "D1": {"w1": _D1_W1, "w2": _D1_W2, "w3": _D1_W3},
    "D2": _d2n_wrong(),
    "D3": {"w1": _D3_W1, "w2": _D3_W2, "w3": _D3_W3, "w4": _D3_W4, "w5": _D3_W5},
}

# The harder B2 and D2 are the defaults; BUILD3_KNOB=b2easy,d2easy selects the easier originals.
HARD_KNOB = {
    "b2easy": {
        "PROMPT": {"B2": _B2_TEXT},
        "FORMAT": {"b2": FORMAT_ANSWERS["b2"]},
        "REF": {"B2": {"dates": list(_B2_KEY_DATES), "empty_months": list(_B2_KEY_EMPTY)}},
        "GRADE": {"B2": _grade_b2},
        "WRONG": {"B2": _b2_wrong()},
    },
    "d2easy": {
        "PROMPT": {"D2": _d2_text(6, 100, 200, 20)},
        "FORMAT": {"d2": FORMAT_ANSWERS["d2"]},
        "REF": {"D2": _D2_REF},
        "GRADE": {"D2": _grade_d2},
        "WRONG": {"D2": _d2_wrong()},
    },
}

KEYS = {
    "B1": "2.25",
    "B2": dict(_B2N_KEY, holidays=list(_B2N_HOL)),
    "B2easy": {"dates": list(_B2_KEY_DATES), "empty_months": list(_B2_KEY_EMPTY)},
    "B3": _B3_KEY,
    "C1": {"owner": _C1_KEY, "ticket": _C1_TICKET["id"], "first_closer": _C1_W1, "decoy_closer": _C1_W2},
    "C2": list(_C2_KEY),
    "C3": dict((r, list(v)) for r, v in _C3_KEY.items()),
    "C_corpus": {"seed": SEED, "event_lines": len(_C["lines"]), "tickets": len(_C["tickets"]), "duplicates": len(_C["links"]),
                 "displaced_lines": _C["displaced"]},
    "D2_ids": _D2N_IDS,
}


# ---------------------------------------------------------------------------------------------
# selfcheck (C5 and generator assertions)
# ---------------------------------------------------------------------------------------------

def _subsets(names):
    for r in range(1, len(names) + 1):
        for c in itertools.combinations(names, r):
            yield frozenset(c)


def selfcheck():
    fails = []

    def need(cond, msg):
        if not cond:
            fails.append(msg)

    # B1 two ways
    need(_b1_key_fraction() == "2.25" and _b1_key_decimal() == "2.25", "B1 key: Fraction/Decimal disagree with 2.25")
    for k, v in WRONG["B1"].items():
        need(Decimal(v) != Decimal("2.25"), "B1 wrong %s equals key" % k)
    # B2 two ways (easy knob and the default)
    need(_b2_compute([]) == (_B2_KEY_DATES, _B2_KEY_EMPTY), "B2 easy key moved")
    need(_b2_compute([]) == _b2_compute_zeller([]), "B2 easy: datetime and Zeller disagree")
    need(_b2n_compute(_B2N_HOL) == _b2n_compute_zeller(_B2N_HOL), "B2: datetime and Zeller disagree")
    need(_b2n_compute([]) == _b2n_compute_zeller([]), "B2 without holidays: datetime and Zeller disagree")
    need(_dt.date(2028, 2, 29).weekday() == 1 and _zeller_dow(2028, 2, 29) == 3, "B2: 29 Feb 2028 is not a Tuesday")
    k = _B2N_KEY
    need(k["billing"][1] == "2028-03-02" and k["billing"][11].startswith("2029"), "B2 key: Feb must roll to March and December into 2029")
    need(any(x.startswith("2029") for x in k["due"]) and len(k["empty_months"]) >= 3, "B2 key: due dates in 2029 and 3+ empty months expected")
    need(any(_dt.date.fromisoformat(h).weekday() >= 5 for h in _B2N_HOL if h.startswith("2028")), "B2: no weekend holiday planted")
    need(k["business_days"] == 250, "B2 business days != 250")
    # B3 two ways
    need(_b3_brute() == _B3_KEY and _b3_dp() == _B3_KEY, "B3: brute force / transfer count != key")
    need(_b3_brute(10) == 2920 and _b3_dp(10) == 2920 and _b3_brute(12) == 14081 and _b3_dp(12) == 14081, "B3 length-10/12 wrong values changed")
    need(_b3_brute(bad=("AA", "BCB", "ACB", "CAC")) == 11179 and _b3_dp(bad=("AA", "BCB", "ACB", "CAC")) == 11179, "B3 W3 pattern drop")
    need(_b3_brute(ends_differ=False) == 9652, "B3 W2")
    need(len(set([_B3_KEY] + list(WRONG["B3"].values()))) == 6, "B3 wrong values not distinct")
    # C: corpus properties
    tk = _C["tickets"]
    need(760 <= len(_C["lines"]) <= 840, "corpus lines %d not about 800" % len(_C["lines"]))
    need(200 <= len(tk) <= 260, "tickets %d not about 230" % len(tk))
    need(len(set(t["id"] for t in tk)) == len(tk), "duplicate ticket ids")
    for t in tk:
        inst = [x["utc"] for x in t["events"]]
        need(len(set(inst)) == len(inst), "shared instant in %s" % t["id"])
    own_region = {}
    for t in tk:
        for x in t["events"]:
            need(own_region.setdefault(x["owner"], t["region"]) == t["region"], "owner %s in two regions" % x["owner"])
            need(x["owner"] in _OWNERS[t["region"]], "owner %s not of region" % x["owner"])
    allnames = [n for r in REGIONS for n in _OWNERS[r]]
    need(len(allnames) == len(set(allnames)), "duplicate owner names")
    # independent re-parse of the rendered prompt text
    blocks = re.findall(r"```\n(.*?)\n```", PROMPT["C1"], re.S)
    need(len(blocks) == 2, "C1 prompt has no corpus and link blocks")
    rp = _reparse(blocks[0] if blocks else "", blocks[1] if len(blocks) > 1 else "")
    need(rp["lines"] == len(_C["lines"]) and rp["tickets"] == len(tk), "re-parse line/ticket counts differ")
    need(rp["c1"] == [(_C1_TICKET["id"], _C1_KEY)], "re-parse C1 differs: %r" % (rp["c1"],))
    need(rp["c2"] == _C2_KEY, "re-parse C2 differs")
    need(rp["c3"] == _C3_KEY, "re-parse C3 differs")
    # planted-case assertions
    need(len(_C2_KEY) >= 10, "C2 key too small: %d" % len(_C2_KEY))
    full = frozenset()
    for sub in _subsets(C2_MISTAKES):
        need(_c2_solve(tk, sub) != _C2_KEY, "C2: mistake subset %s does not change the answer" % sorted(sub))
    for sub in _subsets(C3_MISTAKES):
        need(_c3_solve(tk, sub)[0] != _C3_KEY, "C3: mistake subset %s does not change the answer" % sorted(sub))
    for name in C3_MISTAKES:
        alt = _c3_solve(tk, frozenset([name]))[0]
        changed = [r for r in REGIONS if alt[r] != _C3_KEY[r]]
        need(len(changed) >= 2, "C3 mistake %s changes only %d region(s)" % (name, len(changed)))
    for r in REGIONS:
        counts = [c for (rr, o), c in _C3_COUNTS.items() if rr == r]
        need(3 in counts and 2 in counts, "C3 region %s lacks an owner at exactly 3 or exactly 2" % r)
    upd_after = 0
    for t in tk:
        evs = sorted(t["events"], key=lambda x: x["utc"])
        cl = [i for i, x in enumerate(evs) if x["typ"] == "closed"]
        if cl and any(x["typ"] == "updated" for x in evs[cl[-1] + 1:]) and not any(
                x["typ"] == "reopened" for x in evs[cl[-1] + 1:]):
            upd_after += 1
    need(upd_after >= 3, "fewer than 3 tickets with an updated event after their last close")
    roles = [t["role"] for t in tk]
    for need_role, n in (("c2-ahead", 2), ("c2-behind", 2), ("c2-reopen", 2), ("c2-sev", 2), ("c2-twice", 1),
                         ("c2-order", 2), ("c2-updated", 3)):
        need(roles.count(need_role) >= n, "role %s has %d tickets, need %d" % (need_role, roles.count(need_role), n))
    need(len(set([_C1_KEY, _C1_W1, _C1_W2])) == 3, "C1 key and wrong values not distinct")
    need(sum(1 for t in tk if t["tags"] in ("legal_hold", "access,legal_hold")) >= 1 and
         sum(1 for t in tk if "legal-holds" in t["tags"]) >= 1, "C1 decoys missing")
    # every WRONG and REF through GRADE
    for tid in TASKS:
        s, d = GRADE[tid](REF[tid])
        need(s == 1.0, "REF %s grades %.3f (%s)" % (tid, s, d))
        for k, v in WRONG[tid].items():
            s, d = GRADE[tid](v)
            need(s < 1.0, "WRONG %s/%s grades %.3f" % (tid, k, s))
            need(v != REF[tid], "WRONG %s/%s equals REF" % (tid, k))
    # D-specific targeted failures
    def failing(items):
        return sorted(n for n, ok in items if not ok)
    need(failing(_d1_items(_D1_W1)) == ["4 bullet order"], "D1 W1 fails %s" % failing(_d1_items(_D1_W1)))
    need(failing(_d1_items(_D1_W2)) == ["6 version once"], "D1 W2 fails %s" % failing(_d1_items(_D1_W2)))
    wd2 = _d2n_wrong()
    need(failing(_d2n_items(wd2["w1"])) == ["10 sum", "11 last title"], "D2 W1 fails %s" % failing(_d2n_items(wd2["w1"])))
    need(failing(_d2n_items(wd2["w2"])) == ["1 ids"], "D2 W2 fails %s" % failing(_d2n_items(wd2["w2"])))
    need(failing(_d2n_items(wd2["w3"])) == ["2 gaps"], "D2 W3 fails %s" % failing(_d2n_items(wd2["w3"])))
    need(failing(_d2n_items(wd2["w4"])) == ["6 no a or e"], "D2 W4 fails %s" % failing(_d2n_items(wd2["w4"])))
    need(failing(_d2n_items(wd2["w5"])) == ["7 unique words"], "D2 W5 fails %s" % failing(_d2n_items(wd2["w5"])))
    need(failing(_d2n_items(_D2N_REF)) == [], "D2 ref fails %s" % failing(_d2n_items(_D2N_REF)))
    need(all(_is_prime(i) and _is_prime(_digit_sum(i)) for i in _D2N_IDS), "D2 reference ids not prime or digit sums not prime")
    need(all(b - a >= 6 for a, b in zip(_D2N_IDS, _D2N_IDS[1:])), "D2 reference id gaps below 6")
    cand = [p for p in range(100, 201) if _is_prime(p) and _is_prime(_digit_sum(p))]
    sols = [c for c in itertools.combinations(cand, 10) if all(b - a >= 6 for a, b in zip(c, c[1:]))]
    need(tuple(_D2N_IDS) in sols and 2 <= len(sols) <= 12, "D2 id solutions: %d (the reference must be one of a few)" % len(sols))
    need(not any(_is_prime(i) for i in (111, 119, 133, 143, 161, 187)), "false primes are prime")
    need(failing(_d3_items(_D3_REF)) == [], "D3 ref fails %s" % failing(_d3_items(_D3_REF)))
    need(failing(_d3_items(_D3_W1)) == ["6 letters"], "D3 W1 fails %s" % failing(_d3_items(_D3_W1)))
    need(failing(_d3_items(_D3_W2)) == ["3 no repeats"], "D3 W2 fails %s" % failing(_d3_items(_D3_W2)))
    need(failing(_d3_items(_D3_W3)) == ["9 last words"], "D3 W3 fails %s" % failing(_d3_items(_D3_W3)))
    need(failing(_d3_items(_D3_W4)) == ["10 first words"], "D3 W4 fails %s" % failing(_d3_items(_D3_W4)))
    need(failing(_d3_items(_D3_W5)) == ["11 last letters"], "D3 W5 fails %s" % failing(_d3_items(_D3_W5)))
    dn = _wl(_D3_REF)
    need(150 <= dn <= 155, "D3 ref letter count %d" % dn)
    # hard knobs
    for kname, b in HARD_KNOB.items():
        for tid in b["REF"]:
            s, d = b["GRADE"][tid](b["REF"][tid])
            need(s == 1.0, "easy-knob %s REF grades %.3f (%s)" % (kname, s, d))
            for k, v in b["WRONG"][tid].items():
                s, d = b["GRADE"][tid](v)
                need(s < 1.0, "easy-knob %s WRONG %s grades %.3f" % (kname, k, s))
    # cross knobs: easy REF must fail hard grader for B2
    need(HARD_KNOB["b2easy"]["GRADE"]["B2"](REF["B2"])[0] < 1.0, "easy B2 grader accepts the (default) hard key")
    need(_grade_b2n(HARD_KNOB["b2easy"]["REF"]["B2"])[0] < 1.0, "hard B2 grader accepts the easy key")
    # graders never raise
    junk = [None, 0, 1.5, True, "", "x", [], {}, [1, 2], {"dates": 5}, {"dates": [1] * 12, "empty_months": [3]},
            {"APAC": 1}, object(), b"bytes", ("a",), "\x00" * 5, {"a": {"b": [None]}}]
    for g in list(GRADE.values()) + [HARD_KNOB["b2easy"]["GRADE"]["B2"], HARD_KNOB["d2easy"]["GRADE"]["D2"]]:
        for j in junk:
            r = g(j)
            need(isinstance(r, tuple) and len(r) == 2 and 0.0 <= r[0] <= 1.0 and isinstance(r[1], str)
                 and (r[0] < 1.0), "grader returned %r on junk %r" % (r, j))
    # prompts contain no keys
    for tid in TASKS:
        need(isinstance(PROMPT[tid], str) and len(PROMPT[tid]) > 100, "prompt %s missing" % tid)
    need("2027-02-01" not in PROMPT["B2"] and "2027-05-31" not in PROMPT["B2"], "B2 prompt leaks key")
    need(_C1_KEY not in PROMPT["C1"].split("Export")[0], "C1 owner in dictionary text")
    return fails


def _main():
    fails = selfcheck()
    corpus = PROMPT["C1"]
    print("selfcheck failures: %d" % len(fails))
    for f in fails:
        print("  FAIL", f)
    print("REF grades:", dict((t, GRADE[t](REF[t])[0]) for t in TASKS))
    print("WRONG max per task:", dict((t, max(GRADE[t](v)[0] for v in WRONG[t].values())) for t in TASKS))
    print("corpus: %d event lines, %d tickets, %d displaced lines, C1 section %d chars" % (
        len(_C["lines"]), len(_C["tickets"]), _C["displaced"], len(corpus)))
    print("prompt chars B/C/D: %d / %d / %d" % (
        sum(len(PROMPT[t]) for t in TASKS if t[0] == "B"), sum(len(PROMPT[t]) for t in TASKS if t[0] == "C"),
        sum(len(PROMPT[t]) for t in TASKS if t[0] == "D")))
    total = sum(len(PROMPT[t]) for t in TASKS)
    print("all sections: %d chars, ~%d tokens at 2.78 chars/token (ESTIMATED)" % (total, int(total / 2.78)))
    print("C2 key size %d, C3 key sizes %s" % (len(_C2_KEY), dict((r, len(v)) for r, v in _C3_KEY.items())))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(_main())
