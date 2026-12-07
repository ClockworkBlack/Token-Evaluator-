import re
from fractions import Fraction
import math


def compare_semver(a, b):
    def parse(v):
        v = v.split('+', 1)[0]
        if '-' in v:
            core, pre = v.split('-', 1)
        else:
            core, pre = v, None
        major, minor, patch = (int(x) for x in core.split('.'))
        return (major, minor, patch), pre

    ca, pa = parse(a)
    cb, pb = parse(b)
    if ca != cb:
        return -1 if ca < cb else 1
    if pa is None and pb is None:
        return 0
    if pa is None:
        return 1
    if pb is None:
        return -1
    ia = pa.split('.')
    ib = pb.split('.')
    for x, y in zip(ia, ib):
        xn = x.isdigit()
        yn = y.isdigit()
        if xn and yn:
            if int(x) != int(y):
                return -1 if int(x) < int(y) else 1
        elif xn and not yn:
            return -1
        elif yn and not xn:
            return 1
        else:
            if x != y:
                return -1 if x < y else 1
    if len(ia) != len(ib):
        return -1 if len(ia) < len(ib) else 1
    return 0


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("not a string")
    s = text
    neg = False
    if s.startswith('-'):
        neg = True
        s = s[1:]
    if not s:
        raise ValueError("empty")

    unit_sec = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    order = {'w': 0, 'd': 1, 'h': 2, 'm': 3, 's': 4}

    part_re = re.compile(r'(\d+(?:\.\d+)?)([wdhms])')
    parts = []
    pos = 0
    while pos < len(s):
        m = part_re.match(s, pos)
        if not m:
            raise ValueError("bad token")
        parts.append((m.group(1), m.group(2)))
        pos = m.end()
    if not parts:
        raise ValueError("no parts")

    prev = -1
    total = Fraction(0)
    for i, (num, unit) in enumerate(parts):
        intpart = num.split('.')[0]
        if len(intpart) > 1 and intpart[0] == '0':
            raise ValueError("leading zero")
        if '.' in num and i != len(parts) - 1:
            raise ValueError("fraction not last")
        idx = order[unit]
        if idx <= prev:
            raise ValueError("unit order")
        prev = idx
        total += Fraction(num) * unit_sec[unit]

    result = int(math.floor(total + Fraction(1, 2)))
    if neg:
        result = -result
    return result


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    items = sorted([list(x) for x in intervals])
    out = [list(items[0])]
    for s, e in items[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
