"""answers.py - solutions for tasks B1-B3 and C1-C3."""

import re


# ---------------------------------------------------------------------------
# B1. compare_semver
# ---------------------------------------------------------------------------

_ASCII_DIGITS = frozenset("0123456789")


def _cmp(x, y):
    return (x > y) - (x < y)


def _is_numeric(identifier):
    return bool(identifier) and all(ch in _ASCII_DIGITS for ch in identifier)


def _cmp_numeric(x, y):
    """Compare two ASCII digit strings by numeric value, whatever their length."""
    x = x.lstrip("0")
    y = y.lstrip("0")
    if len(x) != len(y):
        return -1 if len(x) < len(y) else 1
    return _cmp(x, y)


def _split_semver(version):
    version = version.split("+", 1)[0]        # build metadata never affects precedence
    core, dash, pre = version.partition("-")  # the core itself never contains "-"
    return core.split("."), (pre.split(".") if dash else None)


def compare_semver(a, b):
    """Return -1, 0 or 1 according to Semantic Versioning 2.0.0 precedence."""
    core_a, pre_a = _split_semver(a)
    core_b, pre_b = _split_semver(b)

    # major, minor, patch: numeric, most significant first
    for x, y in zip(core_a, core_b):
        result = _cmp_numeric(x, y)
        if result:
            return result

    # a pre-release ranks below the corresponding normal version
    if pre_a is None or pre_b is None:
        return (pre_a is None) - (pre_b is None)

    for x, y in zip(pre_a, pre_b):
        x_numeric, y_numeric = _is_numeric(x), _is_numeric(y)
        if x_numeric and y_numeric:
            result = _cmp_numeric(x, y)        # numeric identifiers: by value
        elif x_numeric or y_numeric:
            result = -1 if x_numeric else 1    # numeric ranks below alphanumeric
        else:
            result = _cmp(x, y)                # alphanumeric: ASCII order
        if result:
            return result

    # all shared identifiers equal: the longer pre-release ranks higher
    return _cmp(len(pre_a), len(pre_b))


# ---------------------------------------------------------------------------
# B2. parse_duration
# ---------------------------------------------------------------------------

_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_UNIT_RANK = {"w": 0, "d": 1, "h": 2, "m": 3, "s": 4}
# integer part without leading zeros, optional ".digits" fraction, then a unit
_PART_RE = re.compile(r"(0|[1-9][0-9]*)(?:\.([0-9]+))?([wdhms])")


def _to_int(digits):
    """int() for an ASCII digit string of any length (avoids the str->int size limit)."""
    value = 0
    for i in range(0, len(digits), 500):
        chunk = digits[i:i + 500]
        value = value * 10 ** len(chunk) + int(chunk)
    return value


def parse_duration(text):
    """Convert a duration such as "1w2d3h4m5s" or "-1.5h" to whole seconds.

    Halves are rounded away from zero. Invalid input raises ValueError."""
    if not isinstance(text, str):
        raise ValueError("duration must be a string")

    negative = text.startswith("-")
    body = text[1:] if negative else text
    if not body:
        raise ValueError("invalid duration: %r" % (text,))

    end = len(body)
    pos = 0
    last_rank = -1
    numerator = 0   # exact total in seconds is numerator / scale
    scale = 1
    while pos < end:
        match = _PART_RE.match(body, pos)
        if match is None:
            raise ValueError("invalid duration: %r" % (text,))
        whole, fraction, unit = match.groups()

        rank = _UNIT_RANK[unit]
        if rank <= last_rank:
            raise ValueError("units repeated or out of order: %r" % (text,))
        last_rank = rank
        pos = match.end()

        seconds = _UNIT_SECONDS[unit]
        numerator += _to_int(whole) * seconds
        if fraction is not None:
            if pos != end:
                raise ValueError("only the last part may have a fraction: %r" % (text,))
            scale = 10 ** len(fraction)
            numerator = numerator * scale + _to_int(fraction) * seconds

    # exact integer arithmetic: nearest integer, halves away from zero
    total = (2 * numerator + scale) // (2 * scale)
    return -total if negative else total


# ---------------------------------------------------------------------------
# B3. merge_intervals
# ---------------------------------------------------------------------------

def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    out = []
    # sorted() over fresh [start, end] copies leaves the caller's data untouched
    for start, end in sorted([s, e] for s, e in intervals):
        if out and start <= out[-1][1]:      # overlaps or touches the last interval
            if end > out[-1][1]:             # never shrink (handles nested intervals)
                out[-1][1] = end
        else:
            out.append([start, end])
    return out


# ---------------------------------------------------------------------------
# C1-C3
# ---------------------------------------------------------------------------
# c1: A is better in both areas (city 81/87 = 93.1% vs 234/270 = 86.7%;
#     rural 192/263 = 73.0% vs 55/80 = 68.8%). B's better overall figure only
#     reflects its mostly-city mix. At 60% rural: A ~ 81.0%, B ~ 75.9%.
# c2: 32 hours of work on two workers gives a lower bound of 16, achieved by
#     W1: A 0-4, D 4-9, C 9-11, G 11-13, I 13-16
#     W2: B 0-3, E 3-7, F 7-10, H 10-16
# c3: FAILED logins in [13:55:00Z, 14:05:00Z): ana, ben, dev, gus, ivy, jon, lee.

ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
