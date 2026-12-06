import math
import re
from fractions import Fraction


def _split_semver(version):
    # Build metadata (after "+") never affects precedence.
    core_and_pre = version.split("+", 1)[0]
    if "-" in core_and_pre:
        core, pre = core_and_pre.split("-", 1)
    else:
        core, pre = core_and_pre, None
    return core, pre


def _cmp(x, y):
    return (x > y) - (x < y)


def compare_semver(a, b):
    core_a, pre_a = _split_semver(a)
    core_b, pre_b = _split_semver(b)

    c = _cmp([int(p) for p in core_a.split(".")],
             [int(p) for p in core_b.split(".")])
    if c != 0:
        return c

    if pre_a is None and pre_b is None:
        return 0
    if pre_a is None:
        return 1
    if pre_b is None:
        return -1

    ids_a = pre_a.split(".")
    ids_b = pre_b.split(".")
    for x, y in zip(ids_a, ids_b):
        x_num = x.isdigit()
        y_num = y.isdigit()
        if x_num and y_num:
            c = _cmp(int(x), int(y))
        elif x_num:
            c = -1
        elif y_num:
            c = 1
        else:
            c = _cmp(x, y)
        if c != 0:
            return c
    return _cmp(len(ids_a), len(ids_b))


_UNIT_ORDER = "wdhms"
_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_PART_RE = re.compile(r"(0|[1-9][0-9]*)(?:\.([0-9]+))?([wdhms])")


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("duration must be a string")
    body = text
    negative = body.startswith("-")
    if negative:
        body = body[1:]
    if not body:
        raise ValueError("empty duration")

    total = Fraction(0)
    last_rank = -1
    pos = 0
    while pos < len(body):
        m = _PART_RE.match(body, pos)
        if m is None:
            raise ValueError("invalid duration: %r" % text)
        whole, frac, unit = m.groups()
        if frac is not None and m.end() != len(body):
            raise ValueError("only the last part may have a fraction")
        rank = _UNIT_ORDER.index(unit)
        if rank <= last_rank:
            raise ValueError("units must be strictly descending and unique")
        last_rank = rank
        value = Fraction(int(whole))
        if frac is not None:
            value += Fraction(int(frac), 10 ** len(frac))
        total += value * _UNIT_SECONDS[unit]
        pos = m.end()

    # Total is non-negative here; floor(x + 1/2) rounds halves up in magnitude.
    seconds = math.floor(total + Fraction(1, 2))
    return -seconds if negative else seconds


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    ordered = sorted(([s, e] for s, e in intervals), key=lambda iv: iv[0])
    out = [ordered[0]]
    for s, e in ordered[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
