import re
from fractions import Fraction


def compare_semver(a, b):
    def parse(v):
        core, _, _build = v.partition('+')
        main, _, pre = core.partition('-')
        nums = tuple(int(x) for x in main.split('.'))
        pre_parts = pre.split('.') if pre else []
        return nums, pre_parts

    def cmp_pre(pa, pb):
        if not pa and not pb:
            return 0
        if not pa:
            return 1
        if not pb:
            return -1
        for x, y in zip(pa, pb):
            xi, yi = x.isdigit(), y.isdigit()
            if xi and yi:
                xv, yv = int(x), int(y)
                if xv != yv:
                    return -1 if xv < yv else 1
            elif xi and not yi:
                return -1
            elif yi and not xi:
                return 1
            else:
                if x != y:
                    return -1 if x < y else 1
        if len(pa) != len(pb):
            return -1 if len(pa) < len(pb) else 1
        return 0

    na, pa = parse(a)
    nb, pb = parse(b)
    if na != nb:
        return -1 if na < nb else 1
    return cmp_pre(pa, pb)


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError
    s = text
    neg = False
    if s.startswith('-'):
        neg = True
        s = s[1:]
    if s == "":
        raise ValueError

    pattern = re.compile(r'(0|[1-9]\d*)(\.\d+)?([wdhms])')
    units_order = {'w': 0, 'd': 1, 'h': 2, 'm': 3, 's': 4}
    multipliers = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}

    pos = 0
    n = len(s)
    total = Fraction(0)
    last_idx = -1
    seen_fraction = False
    count = 0

    while pos < n:
        if seen_fraction:
            raise ValueError
        m = pattern.match(s, pos)
        if not m:
            raise ValueError
        num_str, frac_str, unit = m.groups()
        idx = units_order[unit]
        if idx <= last_idx:
            raise ValueError
        last_idx = idx
        if frac_str:
            seen_fraction = True
            value = Fraction(num_str + frac_str)
        else:
            value = Fraction(num_str)
        total += value * multipliers[unit]
        pos = m.end()
        count += 1

    if count == 0:
        raise ValueError

    if neg:
        total = -total

    sign = 1 if total >= 0 else -1
    a = abs(total) + Fraction(1, 2)
    rounded = a.numerator // a.denominator
    return sign * rounded


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    sorted_intervals = sorted(intervals, key=lambda iv: (iv[0], iv[1]))
    out = [list(sorted_intervals[0])]
    for s, e in sorted_intervals[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
