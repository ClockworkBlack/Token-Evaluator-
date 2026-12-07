from fractions import Fraction


def compare_semver(a, b):
    def parse(v):
        if '+' in v:
            v = v.split('+', 1)[0]
        pre = None
        if '-' in v:
            main, pre = v.split('-', 1)
        else:
            main = v
        major, minor, patch = main.split('.')
        return (int(major), int(minor), int(patch), pre)

    ma, mi, pa, pre_a = parse(a)
    mb, mib, pb, pre_b = parse(b)

    if (ma, mi, pa) != (mb, mib, pb):
        return -1 if (ma, mi, pa) < (mb, mib, pb) else 1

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
            na, nb = int(ia), int(ib)
            if na != nb:
                return -1 if na < nb else 1
        elif a_num and not b_num:
            return -1
        elif not a_num and b_num:
            return 1
        else:
            if ia != ib:
                return -1 if ia < ib else 1

    if len(ids_a) == len(ids_b):
        return 0
    return -1 if len(ids_a) < len(ids_b) else 1


def parse_duration(text):
    if not isinstance(text, str) or not text:
        raise ValueError("invalid duration")
    negative = False
    i = 0
    if text[0] == '-':
        negative = True
        i = 1
    if i >= len(text):
        raise ValueError("invalid duration")

    unit_order = {'w': 0, 'd': 1, 'h': 2, 'm': 3, 's': 4}
    unit_seconds = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    last_unit_idx = -1
    total = Fraction(0)
    parts_seen = 0

    while i < len(text):
        start = i
        while i < len(text) and '0' <= text[i] <= '9':
            i += 1
        if start == i:
            raise ValueError("invalid duration")
        int_part = text[start:i]
        if len(int_part) > 1 and int_part[0] == '0':
            raise ValueError("leading zero")

        frac_part = None
        if i < len(text) and text[i] == '.':
            i += 1
            fstart = i
            while i < len(text) and '0' <= text[i] <= '9':
                i += 1
            if fstart == i:
                raise ValueError("invalid fraction")
            frac_part = text[fstart:i]

        if i >= len(text):
            raise ValueError("missing unit")
        unit = text[i]
        if unit not in unit_seconds:
            raise ValueError("bad unit")
        i += 1

        unit_idx = unit_order[unit]
        if unit_idx <= last_unit_idx:
            raise ValueError("unit order")
        last_unit_idx = unit_idx

        if frac_part is not None and i != len(text):
            raise ValueError("fraction not last")

        if frac_part is not None:
            num = Fraction(int(int_part + frac_part), 10 ** len(frac_part))
        else:
            num = Fraction(int(int_part))

        total += num * unit_seconds[unit]
        parts_seen += 1

    if parts_seen == 0:
        raise ValueError("empty")

    n = total.numerator
    d = total.denominator
    q, r = divmod(n, d)
    if 2 * r >= d:
        q += 1
    if negative:
        q = -q
    return q


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    items = sorted([list(iv) for iv in intervals])
    out = [items[0]]
    for s, e in items[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
