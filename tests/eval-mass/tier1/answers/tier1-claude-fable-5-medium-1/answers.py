import re
import math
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

    a_core, a_pre = parse(a)
    b_core, b_pre = parse(b)

    if a_core != b_core:
        return -1 if a_core < b_core else 1

    if a_pre is None and b_pre is None:
        return 0
    if a_pre is None:
        return 1
    if b_pre is None:
        return -1

    for x, y in zip(a_pre, b_pre):
        x_num, y_num = x.isdigit(), y.isdigit()
        if x_num and y_num:
            if int(x) != int(y):
                return -1 if int(x) < int(y) else 1
        elif x_num:
            return -1
        elif y_num:
            return 1
        else:
            if x != y:
                return -1 if x < y else 1

    if len(a_pre) != len(b_pre):
        return -1 if len(a_pre) < len(b_pre) else 1
    return 0


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("duration must be a string")
    s = text
    negative = False
    if s.startswith("-"):
        negative = True
        s = s[1:]

    part_re = re.compile(r"(0|[1-9][0-9]*)(\.[0-9]+)?([wdhms])")
    pos = 0
    parts = []
    while pos < len(s):
        m = part_re.match(s, pos)
        if not m:
            raise ValueError("invalid duration: %r" % text)
        parts.append(m)
        pos = m.end()
    if not parts:
        raise ValueError("invalid duration: %r" % text)

    order = "wdhms"
    unit_seconds = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
    last_idx = -1
    total = Fraction(0)
    for i, m in enumerate(parts):
        int_part, frac_part, unit = m.group(1), m.group(2), m.group(3)
        idx = order.index(unit)
        if idx <= last_idx:
            raise ValueError("invalid duration: %r" % text)
        last_idx = idx
        if frac_part is not None and i != len(parts) - 1:
            raise ValueError("invalid duration: %r" % text)
        value = Fraction(int_part + (frac_part or ""))
        total += value * unit_seconds[unit]

    rounded = math.floor(total + Fraction(1, 2))
    return -rounded if negative else rounded


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    ivs = sorted([s, e] for s, e in intervals)
    out = []
    for s, e in ivs:
        if out and s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
