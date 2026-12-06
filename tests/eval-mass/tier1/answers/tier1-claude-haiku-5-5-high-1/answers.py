import re
from fractions import Fraction


# ---------------------------------------------------------------------------
# B1. compare_semver
# ---------------------------------------------------------------------------

def _cmp(x, y):
    return (x > y) - (x < y)


def _parse_semver(v):
    # Build metadata (after "+") has no effect on precedence.
    version = v.split("+", 1)[0]
    # The core (MAJOR.MINOR.PATCH) never contains "-", so the first "-"
    # starts the pre-release, which may itself contain "-".
    main, _, pre = version.partition("-")
    major, minor, patch = (int(x) for x in main.split("."))
    ids = pre.split(".") if pre else []
    return (major, minor, patch), ids


def _compare_pre(ids_a, ids_b):
    # A version without a pre-release has higher precedence.
    if not ids_a and not ids_b:
        return 0
    if not ids_a:
        return 1
    if not ids_b:
        return -1
    for x, y in zip(ids_a, ids_b):
        x_num, y_num = x.isdigit(), y.isdigit()
        if x_num and y_num:
            c = _cmp(int(x), int(y))
        elif x_num:
            c = -1  # numeric identifiers have lower precedence
        elif y_num:
            c = 1
        else:
            c = _cmp(x, y)  # ASCII lexical order
        if c:
            return c
    # A larger set of identifiers wins when all preceding ones are equal.
    return _cmp(len(ids_a), len(ids_b))


def compare_semver(a, b):
    core_a, pre_a = _parse_semver(a)
    core_b, pre_b = _parse_semver(b)
    c = _cmp(core_a, core_b)
    if c:
        return c
    return _compare_pre(pre_a, pre_b)


# ---------------------------------------------------------------------------
# B2. parse_duration
# ---------------------------------------------------------------------------

_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_UNIT_ORDER = "wdhms"
# Integer part: "0" or a non-zero digit followed by digits. Optional fraction.
_PART = re.compile(r"(0|[1-9][0-9]*)(\.[0-9]+)?([wdhms])")


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("duration must be a string")

    s = text
    negative = s.startswith("-")
    if negative:
        s = s[1:]
    if not s:
        raise ValueError(f"invalid duration: {text!r}")

    total = Fraction(0)
    pos = 0
    last_index = -1
    while pos < len(s):
        m = _PART.match(s, pos)
        if m is None:
            raise ValueError(f"invalid duration: {text!r}")
        whole, frac, unit = m.group(1), m.group(2), m.group(3)
        # Only the last part may carry a fractional value.
        if frac is not None and m.end() != len(s):
            raise ValueError(f"invalid duration: {text!r}")
        index = _UNIT_ORDER.index(unit)
        # Units must be strictly descending (w, d, h, m, s), each at most once.
        if index <= last_index:
            raise ValueError(f"invalid duration: {text!r}")
        last_index = index
        value = Fraction(whole + (frac or ""))
        total += value * _SECONDS[unit]
        pos = m.end()

    # total >= 0 here; floor(total + 1/2) rounds halves away from zero.
    magnitude = int(total + Fraction(1, 2))
    return -magnitude if negative else magnitude


# ---------------------------------------------------------------------------
# B3. merge_intervals
# ---------------------------------------------------------------------------

def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    out = []
    # sorted() returns a new list, so the input order is preserved.
    for s, e in sorted(intervals, key=lambda iv: iv[0]):
        if out and s <= out[-1][1]:  # touching endpoints also merge
            if e > out[-1][1]:       # keep the larger end (handles nesting)
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


# ---------------------------------------------------------------------------
# Answers
# ---------------------------------------------------------------------------

# C1: A's rural-weighted rate (~81%) beats B's (~76%) when ~60% of parcels are rural.
# C2: Total work is 32 h on 2 workers, so 16 h is a lower bound, and a schedule
#     reaching it exists: W1 = A, D, C, G, I; W2 = B, F, E, H.
# C3: Users with a FAILED login in [13:55:00, 14:05:00) UTC: ana, ben, dev, gus,
#     ivy, jon, lee.
ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
