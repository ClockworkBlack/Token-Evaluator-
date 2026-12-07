"""Solutions for B1-B3 plus answers to C1-C3."""

import re
from fractions import Fraction
from math import floor


# ---------------------------------------------------------------- B1

def _semver_parse(v):
    """Split a SemVer string into (version numbers, prerelease identifiers).

    Build metadata is discarded because it does not affect precedence.
    """
    if not isinstance(v, str):
        raise ValueError("version must be a string")
    core = v
    plus = core.find("+")
    if plus != -1:
        core = core[:plus]
    pre = None
    dash = core.find("-")
    if dash != -1:
        pre = core[dash + 1:]
        core = core[:dash]
    nums = [int(part) for part in core.split(".")]
    ids = pre.split(".") if pre is not None else None
    return nums, ids


def _cmp(x, y):
    return -1 if x < y else (1 if x > y else 0)


def _cmp_pre_ident(x, y):
    x_num = x.isdigit()
    y_num = y.isdigit()
    if x_num and y_num:
        return _cmp(int(x), int(y))
    if x_num:
        return -1          # numeric identifiers rank lower
    if y_num:
        return 1
    return _cmp(x, y)      # ASCII ordering


def compare_semver(a, b):
    """Compare two SemVer 2.0.0 strings; return -1, 0 or 1."""
    a_nums, a_pre = _semver_parse(a)
    b_nums, b_pre = _semver_parse(b)

    for x, y in zip(a_nums, b_nums):
        c = _cmp(x, y)
        if c:
            return c
    c = _cmp(len(a_nums), len(b_nums))
    if c:
        return c

    # A version without prerelease has higher precedence.
    if a_pre is None and b_pre is None:
        return 0
    if a_pre is None:
        return 1
    if b_pre is None:
        return -1

    for x, y in zip(a_pre, b_pre):
        c = _cmp_pre_ident(x, y)
        if c:
            return c
    return _cmp(len(a_pre), len(b_pre))


# ---------------------------------------------------------------- B2

_PART_RE = re.compile(r"(0|[1-9][0-9]*)(?:\.([0-9]+))?([wdhms])")

_UNIT_ORDER = "wdhms"
_UNIT_SECONDS = {
    "w": 604800,
    "d": 86400,
    "h": 3600,
    "m": 60,
    "s": 1,
}


def parse_duration(text):
    """Convert a duration string such as '-1w2d3h4m5.5s' to whole seconds."""
    if not isinstance(text, str):
        raise ValueError("duration must be a string")

    body = text
    negative = False
    if body.startswith("-"):
        negative = True
        body = body[1:]
    if not body:
        raise ValueError("invalid duration: %r" % (text,))

    parts = []
    pos = 0
    while pos < len(body):
        m = _PART_RE.match(body, pos)
        if m is None:
            raise ValueError("invalid duration: %r" % (text,))
        parts.append(m)
        pos = m.end()

    units = [m.group(3) for m in parts]
    ranks = [_UNIT_ORDER.index(u) for u in units]
    for i in range(len(ranks) - 1):
        if ranks[i] >= ranks[i + 1]:
            raise ValueError("units must be in strictly descending order: %r"
                             % (text,))

    for m in parts[:-1]:
        if m.group(2) is not None:
            raise ValueError("only the last part may have a fraction: %r"
                             % (text,))

    total = Fraction(0)
    for m in parts:
        whole, frac, unit = m.group(1), m.group(2), m.group(3)
        value = Fraction(int(whole))
        if frac is not None:
            value += Fraction(int(frac), 10 ** len(frac))
        total += value * _UNIT_SECONDS[unit]

    # Round halves away from zero: total is non-negative here.
    seconds = floor(total + Fraction(1, 2))
    return -seconds if negative else seconds


# ---------------------------------------------------------------- B3

def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    items = sorted([start, end] for start, end in intervals)
    if not items:
        return []
    out = [items[0]]
    for s, e in items[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


# ---------------------------------------------------------------- C1-C3

ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
