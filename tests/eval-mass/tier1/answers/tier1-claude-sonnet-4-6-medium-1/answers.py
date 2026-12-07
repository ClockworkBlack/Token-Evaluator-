import re
import math


def compare_semver(a, b):
    def parse(v):
        if '+' in v:
            v = v[:v.index('+')]
        pre = None
        if '-' in v:
            idx = v.index('-')
            pre = v[idx + 1:]
            v = v[:idx]
        major, minor, patch = map(int, v.split('.'))
        pre_parts = pre.split('.') if pre is not None else None
        return (major, minor, patch), pre_parts

    (ma, mia, pa), pre_a = parse(a)
    (mb, mib, pb), pre_b = parse(b)

    for x, y in [(ma, mb), (mia, mib), (pa, pb)]:
        if x < y:
            return -1
        if x > y:
            return 1

    if pre_a is None and pre_b is None:
        return 0
    if pre_a is None:
        return 1
    if pre_b is None:
        return -1

    for id_a, id_b in zip(pre_a, pre_b):
        a_num = id_a.isdigit()
        b_num = id_b.isdigit()
        if a_num and b_num:
            x, y = int(id_a), int(id_b)
            if x < y:
                return -1
            if x > y:
                return 1
        elif a_num:
            return -1
        elif b_num:
            return 1
        else:
            if id_a < id_b:
                return -1
            if id_a > id_b:
                return 1

    if len(pre_a) < len(pre_b):
        return -1
    if len(pre_a) > len(pre_b):
        return 1
    return 0


def parse_duration(text):
    if not text:
        raise ValueError("empty input")

    s = text
    negative = False
    if s[0] == '-':
        negative = True
        s = s[1:]

    if not s:
        raise ValueError("no content after sign")

    unit_order = ['w', 'd', 'h', 'm', 's']
    unit_secs = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}

    pattern = re.compile(r'^(\d+(?:\.\d+)?)([wdhms])')
    last_idx = -1
    total = 0.0

    while s:
        m = pattern.match(s)
        if not m:
            raise ValueError(f"invalid at: {s!r}")

        num_str, unit = m.group(1), m.group(2)
        s = s[m.end():]

        int_part = num_str.split('.')[0]
        if len(int_part) > 1 and int_part[0] == '0':
            raise ValueError("leading zero")

        if '.' in num_str and s:
            raise ValueError("fraction only allowed in last part")

        idx = unit_order.index(unit)
        if idx <= last_idx:
            raise ValueError("units out of order or repeated")
        last_idx = idx

        total += float(num_str) * unit_secs[unit]

    result = math.floor(total + 0.5)
    return -result if negative else result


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
