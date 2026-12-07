import re
from fractions import Fraction


def compare_semver(a, b):
    def parse(v):
        if '+' in v:
            v = v.split('+', 1)[0]
        if '-' in v:
            main, pre = v.split('-', 1)
            pre_parts = pre.split('.')
        else:
            main = v
            pre_parts = []
        nums = [int(x) for x in main.split('.')]
        return nums, pre_parts

    an, ap = parse(a)
    bn, bp = parse(b)
    for x, y in zip(an, bn):
        if x != y:
            return -1 if x < y else 1
    if not ap and not bp:
        return 0
    if not ap:
        return 1
    if not bp:
        return -1
    for x, y in zip(ap, bp):
        xn = x.isdigit()
        yn = y.isdigit()
        if xn and yn:
            xi, yi = int(x), int(y)
            if xi != yi:
                return -1 if xi < yi else 1
        elif xn:
            return -1
        elif yn:
            return 1
        else:
            if x != y:
                return -1 if x < y else 1
    if len(ap) != len(bp):
        return -1 if len(ap) < len(bp) else 1
    return 0


def parse_duration(text):
    if not isinstance(text, str) or not text:
        raise ValueError("invalid duration")
    sign = 1
    s = text
    if s[0] == '-':
        sign = -1
        s = s[1:]
    if not s:
        raise ValueError("invalid duration")
    pattern = re.compile(r'(0|[1-9]\d*)(?:\.(\d+))?([wdhms])')
    pos = 0
    parts = []
    while pos < len(s):
        m = pattern.match(s, pos)
        if m is None:
            raise ValueError("invalid duration")
        parts.append(m)
        pos = m.end()
    if not parts:
        raise ValueError("invalid duration")
    unit_order = {'w': 0, 'd': 1, 'h': 2, 'm': 3, 's': 4}
    unit_sec = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    seen_idx = []
    total = Fraction(0)
    for i, m in enumerate(parts):
        intpart, frac, unit = m.group(1), m.group(2), m.group(3)
        if frac is not None and i != len(parts) - 1:
            raise ValueError("invalid duration")
        idx = unit_order[unit]
        if seen_idx and idx <= seen_idx[-1]:
            raise ValueError("invalid duration")
        seen_idx.append(idx)
        if frac is not None:
            val = Fraction(int(intpart + frac), 10 ** len(frac))
        else:
            val = Fraction(int(intpart))
        total += val * unit_sec[unit]
    total *= sign
    if total >= 0:
        n, d = total.numerator, total.denominator
        result = (2 * n + d) // (2 * d)
    else:
        neg = -total
        n, d = neg.numerator, neg.denominator
        result = -((2 * n + d) // (2 * d))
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


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
