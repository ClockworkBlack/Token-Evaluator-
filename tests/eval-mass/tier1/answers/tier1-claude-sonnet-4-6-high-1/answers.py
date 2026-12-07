import re
import math


def compare_semver(a, b):
    def parse(v):
        v = v.split('+')[0]
        parts = v.split('-', 1)
        major, minor, patch = map(int, parts[0].split('.'))
        pre = parts[1] if len(parts) > 1 else None
        return (major, minor, patch), pre

    (ma, na, pa), pre_a = parse(a)
    (mb, nb, pb), pre_b = parse(b)

    for x, y in [(ma, mb), (na, nb), (pa, pb)]:
        if x < y: return -1
        if x > y: return 1

    if pre_a is None and pre_b is None:
        return 0
    if pre_a is None:
        return 1
    if pre_b is None:
        return -1

    ids_a = pre_a.split('.')
    ids_b = pre_b.split('.')

    for ia, ib in zip(ids_a, ids_b):
        a_num = ia.isdigit()
        b_num = ib.isdigit()
        if a_num and b_num:
            x, y = int(ia), int(ib)
            if x < y: return -1
            if x > y: return 1
        elif a_num:
            return -1
        elif b_num:
            return 1
        else:
            if ia < ib: return -1
            if ia > ib: return 1

    if len(ids_a) < len(ids_b): return -1
    if len(ids_a) > len(ids_b): return 1
    return 0


def parse_duration(text):
    if not text:
        raise ValueError("empty")

    negative = text.startswith('-')
    s = text[1:] if negative else text

    if not s:
        raise ValueError("no parts")

    unit_seconds = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    unit_order = ['w', 'd', 'h', 'm', 's']
    pattern = re.compile(r'^(\d+(?:\.\d+)?)([wdhms])(.*)', re.DOTALL)

    total = 0.0
    last_unit_idx = -1

    while s:
        m = pattern.match(s)
        if not m:
            raise ValueError(f"invalid: {s!r}")

        num_str, unit, rest = m.group(1), m.group(2), m.group(3)

        int_part = num_str.split('.')[0]
        if len(int_part) > 1 and int_part[0] == '0':
            raise ValueError("leading zero")

        if '.' in num_str and rest:
            raise ValueError("fraction not in last part")

        unit_idx = unit_order.index(unit)
        if unit_idx <= last_unit_idx:
            raise ValueError("units out of order")
        last_unit_idx = unit_idx

        total += float(num_str) * unit_seconds[unit]
        s = rest

    if negative:
        total = -total

    if total >= 0:
        return int(math.floor(total + 0.5))
    else:
        return -int(math.floor(-total + 0.5))


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    sorted_ivs = sorted(intervals)
    out = [[sorted_ivs[0][0], sorted_ivs[0][1]]]
    for s, e in sorted_ivs[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
