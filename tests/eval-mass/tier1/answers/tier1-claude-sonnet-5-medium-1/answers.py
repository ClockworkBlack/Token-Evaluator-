import re
import math


def compare_semver(a, b):
    def parse(v):
        main = v.split('+', 1)[0]
        if '-' in main:
            core, pre = main.split('-', 1)
        else:
            core, pre = main, None
        nums = tuple(int(x) for x in core.split('.'))
        pre_ids = pre.split('.') if pre is not None else None
        return nums, pre_ids

    def cmp_ids(x, y):
        xnum, ynum = x.isdigit(), y.isdigit()
        if xnum and ynum:
            xi, yi = int(x), int(y)
            return (xi > yi) - (xi < yi)
        if xnum and not ynum:
            return -1
        if ynum and not xnum:
            return 1
        return (x > y) - (x < y)

    na, pa = parse(a)
    nb, pb = parse(b)
    if na != nb:
        return 1 if na > nb else -1
    if pa is None and pb is None:
        return 0
    if pa is None:
        return 1
    if pb is None:
        return -1
    for xa, xb in zip(pa, pb):
        c = cmp_ids(xa, xb)
        if c != 0:
            return c
    if len(pa) != len(pb):
        return -1 if len(pa) < len(pb) else 1
    return 0


def parse_duration(text):
    neg = False
    s = text
    if s.startswith('-'):
        neg = True
        s = s[1:]

    units_order = ['w', 'd', 'h', 'm', 's']
    unit_seconds = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    pattern = re.compile(r'(0|[1-9]\d*)(\.\d+)?([wdhms])')

    if not s:
        raise ValueError(f"invalid duration: {text}")

    parts = []
    pos = 0
    n = len(s)
    while pos < n:
        m = pattern.match(s, pos)
        if not m:
            raise ValueError(f"invalid duration: {text}")
        parts.append(m.groups())
        pos = m.end()

    if not parts:
        raise ValueError(f"invalid duration: {text}")

    last_unit_index = -1
    total = 0.0
    for i, (num_str, frac_str, unit) in enumerate(parts):
        idx = units_order.index(unit)
        if idx <= last_unit_index:
            raise ValueError(f"invalid duration: {text}")
        last_unit_index = idx
        if frac_str is not None and i != len(parts) - 1:
            raise ValueError(f"invalid duration: {text}")
        value = float(num_str + (frac_str or ''))
        total += value * unit_seconds[unit]

    result = math.floor(total + 0.5)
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
    ordered = sorted(intervals, key=lambda x: (x[0], x[1]))
    out = [[ordered[0][0], ordered[0][1]]]
    for s, e in ordered[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
