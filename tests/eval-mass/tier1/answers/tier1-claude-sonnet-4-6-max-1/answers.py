from decimal import Decimal, ROUND_HALF_UP


def compare_semver(a, b):
    def parse(v):
        v = v.split('+')[0]
        parts = v.split('-', 1)
        core = parts[0]
        pre = parts[1] if len(parts) > 1 else None
        major, minor, patch = map(int, core.split('.'))
        return (major, minor, patch), pre

    (ma, mia, pa), prea = parse(a)
    (mb, mib, pb), preb = parse(b)

    for x, y in [(ma, mb), (mia, mib), (pa, pb)]:
        if x < y:
            return -1
        if x > y:
            return 1

    if prea is None and preb is None:
        return 0
    if prea is None:
        return 1
    if preb is None:
        return -1

    ids_a = prea.split('.')
    ids_b = preb.split('.')

    for ia, ib in zip(ids_a, ids_b):
        num_a = ia.isdigit()
        num_b = ib.isdigit()
        if num_a and num_b:
            na, nb = int(ia), int(ib)
            if na < nb:
                return -1
            if na > nb:
                return 1
        elif num_a:
            return -1
        elif num_b:
            return 1
        else:
            if ia < ib:
                return -1
            if ia > ib:
                return 1

    if len(ids_a) < len(ids_b):
        return -1
    if len(ids_a) > len(ids_b):
        return 1
    return 0


def parse_duration(text):
    if not text:
        raise ValueError("empty string")

    negative = False
    s = text
    if s.startswith('-'):
        negative = True
        s = s[1:]

    if not s:
        raise ValueError("no duration after sign")

    units = ['w', 'd', 'h', 'm', 's']
    unit_seconds = {'w': 7 * 24 * 3600, 'd': 24 * 3600, 'h': 3600, 'm': 60, 's': 1}

    parts = []
    pos = 0
    while pos < len(s):
        start = pos
        while pos < len(s) and s[pos].isdigit():
            pos += 1

        if pos == start:
            raise ValueError(f"expected digit at position {pos}")

        int_part = s[start:pos]
        if len(int_part) > 1 and int_part[0] == '0':
            raise ValueError("leading zeros not allowed")

        frac_part = None
        if pos < len(s) and s[pos] == '.':
            pos += 1
            frac_start = pos
            while pos < len(s) and s[pos].isdigit():
                pos += 1
            if pos == frac_start:
                raise ValueError("empty fractional part")
            frac_part = s[frac_start:pos]

        if pos >= len(s) or s[pos] not in unit_seconds:
            raise ValueError(f"expected unit at position {pos}")

        unit = s[pos]
        pos += 1
        parts.append((int_part, frac_part, unit))

    if not parts:
        raise ValueError("no parts found")

    unit_index = {u: i for i, u in enumerate(units)}
    last_idx = -1
    for i, (int_part, frac_part, unit) in enumerate(parts):
        idx = unit_index[unit]
        if idx <= last_idx:
            raise ValueError("units must be in strictly descending order")
        last_idx = idx
        if frac_part is not None and i != len(parts) - 1:
            raise ValueError("fraction only allowed in last part")

    total = Decimal(0)
    for int_part, frac_part, unit in parts:
        if frac_part is not None:
            value = Decimal(int_part + '.' + frac_part)
        else:
            value = Decimal(int_part)
        total += value * unit_seconds[unit]

    result = int(total.to_integral_value(rounding=ROUND_HALF_UP))
    return -result if negative else result


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    sorted_ivs = sorted([s, e] for s, e in intervals)
    out = [sorted_ivs[0]]
    for s, e in sorted_ivs[1:]:
        if s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
