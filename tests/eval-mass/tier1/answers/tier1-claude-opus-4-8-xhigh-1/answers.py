import re
from fractions import Fraction


def compare_semver(a, b):
    """Compare two SemVer 2.0.0 strings. Return -1, 0 or 1 by precedence."""
    def parse(v):
        plus = v.find('+')
        if plus != -1:
            v = v[:plus]
        dash = v.find('-')
        if dash != -1:
            core, pre = v[:dash], v[dash + 1:]
        else:
            core, pre = v, None
        major, minor, patch = (int(x) for x in core.split('.'))
        return (major, minor, patch), pre

    core_a, pre_a = parse(a)
    core_b, pre_b = parse(b)

    if core_a < core_b:
        return -1
    if core_a > core_b:
        return 1

    # cores equal: compare pre-release
    if pre_a is None and pre_b is None:
        return 0
    if pre_a is None:
        return 1          # a has no pre-release -> higher precedence
    if pre_b is None:
        return -1

    ids_a = pre_a.split('.')
    ids_b = pre_b.split('.')
    for x, y in zip(ids_a, ids_b):
        xn, yn = x.isdigit(), y.isdigit()
        if xn and yn:
            xi, yi = int(x), int(y)
            if xi < yi:
                return -1
            if xi > yi:
                return 1
        elif xn and not yn:
            return -1     # numeric < alphanumeric
        elif yn and not xn:
            return 1
        else:
            if x < y:
                return -1
            if x > y:
                return 1
    if len(ids_a) < len(ids_b):
        return -1
    if len(ids_a) > len(ids_b):
        return 1
    return 0


def parse_duration(text):
    """Convert a duration string to whole seconds (half away from zero)."""
    if not isinstance(text, str):
        raise ValueError("expected a string")

    s = text
    neg = False
    if s.startswith('-'):
        neg = True
        s = s[1:]
    if s == '':
        raise ValueError("empty duration")

    pattern = re.compile(r'(0|[1-9]\d*)(\.\d+)?([wdhms])')
    pos = 0
    parts = []
    while pos < len(s):
        m = pattern.match(s, pos)
        if m is None:
            raise ValueError("invalid duration")
        parts.append((m.group(1), m.group(2), m.group(3)))
        pos = m.end()

    order = {'w': 0, 'd': 1, 'h': 2, 'm': 3, 's': 4}
    unit_seconds = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}

    last_order = -1
    total = Fraction(0)
    n = len(parts)
    for i, (num, frac, unit) in enumerate(parts):
        o = order[unit]
        if o <= last_order:
            raise ValueError("units out of order or repeated")
        last_order = o
        if frac is not None and i != n - 1:
            raise ValueError("only the last part may have a fraction")
        value = Fraction(num)
        if frac is not None:
            digits = frac[1:]
            value += Fraction(int(digits), 10 ** len(digits))
        total += value * unit_seconds[unit]

    numn = total.numerator
    den = total.denominator
    q, r = divmod(numn, den)
    if 2 * r >= den:
        q += 1
    return -q if neg else q


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    items = sorted([list(iv) for iv in intervals])
    out = [list(items[0])]
    for s, e in items[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
