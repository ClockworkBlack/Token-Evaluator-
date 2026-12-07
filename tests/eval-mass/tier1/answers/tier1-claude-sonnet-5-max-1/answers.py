import re
from fractions import Fraction


def compare_semver(a, b):
    """Compare two SemVer 2.0.0 strings. Returns -1, 0 or 1."""

    def parse(v):
        v = v.split('+', 1)[0]  # strip build metadata
        core, _, pre = v.partition('-')
        core_tuple = tuple(int(x) for x in core.split('.'))
        pre_list = pre.split('.') if pre else []
        return core_tuple, pre_list

    def cmp_identifier(x, y):
        x_is_num = x.isdigit()
        y_is_num = y.isdigit()
        if x_is_num and y_is_num:
            xi, yi = int(x), int(y)
            return (xi > yi) - (xi < yi)
        if x_is_num:
            return -1
        if y_is_num:
            return 1
        return (x > y) - (x < y)

    core_a, pre_a = parse(a)
    core_b, pre_b = parse(b)

    if core_a != core_b:
        return (core_a > core_b) - (core_a < core_b)

    if not pre_a and not pre_b:
        return 0
    if not pre_a:
        return 1
    if not pre_b:
        return -1

    for x, y in zip(pre_a, pre_b):
        c = cmp_identifier(x, y)
        if c != 0:
            return c

    if len(pre_a) != len(pre_b):
        return -1 if len(pre_a) < len(pre_b) else 1
    return 0


_UNIT_SECONDS = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
_UNIT_ORDER = 'wdhms'
_PART_RE = re.compile(r'(0|[1-9]\d*)(?:\.(\d+))?([wdhms])')


def parse_duration(text):
    """Parse a duration string into whole seconds (half rounds away from zero)."""
    if text == '':
        raise ValueError(text)
    neg = text.startswith('-')
    s = text[1:] if neg else text
    if s == '':
        raise ValueError(text)

    pos = 0
    last_unit_index = -1
    total = Fraction(0)
    n = len(s)
    while pos < n:
        m = _PART_RE.match(s, pos)
        if not m:
            raise ValueError(text)
        int_part, frac_part, unit = m.groups()
        unit_index = _UNIT_ORDER.index(unit)
        if unit_index <= last_unit_index:
            raise ValueError(text)
        last_unit_index = unit_index
        end_pos = m.end()
        if frac_part is not None and end_pos != n:
            raise ValueError(text)
        value = Fraction(int_part + '.' + frac_part) if frac_part is not None else Fraction(int(int_part))
        total += value * _UNIT_SECONDS[unit]
        pos = end_pos

    num, den = total.numerator, total.denominator
    q, r = divmod(num, den)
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
    ordered = sorted(intervals, key=lambda iv: (iv[0], iv[1]))
    out = [[ordered[0][0], ordered[0][1]]]
    for s, e in ordered[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
