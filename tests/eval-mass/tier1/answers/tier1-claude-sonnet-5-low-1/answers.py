import re
import math


def compare_semver(a, b):
    def parse(v):
        v = v.split('+', 1)[0]
        if '-' in v:
            core, pre = v.split('-', 1)
        else:
            core, pre = v, None
        major, minor, patch = (int(x) for x in core.split('.'))
        pre_ids = pre.split('.') if pre is not None else None
        return (major, minor, patch, pre_ids)

    def cmp_ids(ia, ib):
        a_num = ia.isdigit()
        b_num = ib.isdigit()
        if a_num and b_num:
            na, nb = int(ia), int(ib)
            return (na > nb) - (na < nb)
        if a_num and not b_num:
            return -1
        if not a_num and b_num:
            return 1
        return (ia > ib) - (ia < ib)

    ma, mna, pa, prea = parse(a)
    mb, mnb, pb, preb = parse(b)

    for x, y in ((ma, mb), (mna, mnb), (pa, pb)):
        if x != y:
            return -1 if x < y else 1

    if prea is None and preb is None:
        return 0
    if prea is None:
        return 1
    if preb is None:
        return -1

    for ia, ib in zip(prea, preb):
        c = cmp_ids(ia, ib)
        if c != 0:
            return c

    if len(prea) != len(preb):
        return -1 if len(prea) < len(preb) else 1
    return 0


def parse_duration(text):
    if not isinstance(text, str) or text == "":
        raise ValueError("invalid duration")

    neg = False
    s = text
    if s.startswith('-'):
        neg = True
        s = s[1:]

    units_order = ['w', 'd', 'h', 'm', 's']
    seconds_per = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    pattern = re.compile(r'(0|[1-9]\d*)(\.(\d+))?([wdhms])')

    pos = 0
    n = len(s)
    total = 0.0
    last_unit_idx = -1
    found_any = False

    while pos < n:
        m = pattern.match(s, pos)
        if not m:
            raise ValueError("invalid duration")
        intpart, _frac_full, fracpart, unit = m.groups()

        idx = units_order.index(unit)
        if idx <= last_unit_idx:
            raise ValueError("invalid duration")
        last_unit_idx = idx

        pos = m.end()
        if fracpart is not None and pos < n:
            raise ValueError("invalid duration")

        if fracpart is not None:
            num_val = float(intpart + '.' + fracpart)
        else:
            num_val = float(intpart)

        total += num_val * seconds_per[unit]
        found_any = True

    if not found_any:
        raise ValueError("invalid duration")

    if neg:
        total = -total

    if total >= 0:
        result = math.floor(total + 0.5)
    else:
        result = -math.floor(-total + 0.5)

    return result


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    sorted_intervals = sorted(intervals)
    out = [[sorted_intervals[0][0], sorted_intervals[0][1]]]
    for s, e in sorted_intervals[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
