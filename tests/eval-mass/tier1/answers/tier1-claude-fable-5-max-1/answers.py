import re
from fractions import Fraction


def compare_semver(a, b):
    def parse(v):
        v = v.split("+", 1)[0]
        if "-" in v:
            core, pre = v.split("-", 1)
            pre = pre.split(".")
        else:
            core, pre = v, None
        return [int(x) for x in core.split(".")], pre

    core_a, pre_a = parse(a)
    core_b, pre_b = parse(b)
    if core_a != core_b:
        return -1 if core_a < core_b else 1
    if pre_a is None and pre_b is None:
        return 0
    if pre_a is None:
        return 1
    if pre_b is None:
        return -1
    for x, y in zip(pre_a, pre_b):
        if x == y:
            continue
        x_num, y_num = x.isdigit(), y.isdigit()
        if x_num and y_num:
            if int(x) != int(y):
                return -1 if int(x) < int(y) else 1
        elif x_num:
            return -1
        elif y_num:
            return 1
        else:
            return -1 if x < y else 1
    if len(pre_a) == len(pre_b):
        return 0
    return -1 if len(pre_a) < len(pre_b) else 1


_PART = re.compile(r"(0|[1-9][0-9]*)(\.[0-9]+)?([wdhms])")
_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_UNIT_ORDER = "wdhms"


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("invalid duration")
    s = text
    negative = s.startswith("-")
    if negative:
        s = s[1:]
    matches = []
    pos = 0
    while pos < len(s):
        m = _PART.match(s, pos)
        if m is None:
            raise ValueError("invalid duration")
        matches.append(m)
        pos = m.end()
    if not matches:
        raise ValueError("invalid duration")
    total = Fraction(0)
    prev_rank = -1
    for i, m in enumerate(matches):
        whole, frac, unit = m.groups()
        if frac is not None and i != len(matches) - 1:
            raise ValueError("invalid duration")
        rank = _UNIT_ORDER.index(unit)
        if rank <= prev_rank:
            raise ValueError("invalid duration")
        prev_rank = rank
        value = Fraction(int(whole))
        if frac is not None:
            digits = frac[1:]
            value += Fraction(int(digits), 10 ** len(digits))
        total += value * _UNIT_SECONDS[unit]
    if negative:
        total = -total
    if total >= 0:
        return int(total + Fraction(1, 2))
    return -int(-total + Fraction(1, 2))


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    out = []
    for s, e in sorted(intervals):
        if out and s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
