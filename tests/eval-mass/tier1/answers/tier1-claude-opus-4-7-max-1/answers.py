def compare_semver(a, b):
    def parse(v):
        if '+' in v:
            v = v.split('+', 1)[0]
        if '-' in v:
            main, pre = v.split('-', 1)
        else:
            main, pre = v, None
        main_parts = [int(x) for x in main.split('.')]
        pre_parts = pre.split('.') if pre is not None else None
        return main_parts, pre_parts

    ma, pa = parse(a)
    mb, pb = parse(b)

    for x, y in zip(ma, mb):
        if x < y:
            return -1
        if x > y:
            return 1

    if pa is None and pb is None:
        return 0
    if pa is None:
        return 1
    if pb is None:
        return -1

    def is_num(s):
        return len(s) > 0 and all('0' <= c <= '9' for c in s)

    for x, y in zip(pa, pb):
        xn = is_num(x)
        yn = is_num(y)
        if xn and yn:
            xi, yi = int(x), int(y)
            if xi < yi:
                return -1
            if xi > yi:
                return 1
        elif xn:
            return -1
        elif yn:
            return 1
        else:
            if x < y:
                return -1
            if x > y:
                return 1

    if len(pa) < len(pb):
        return -1
    if len(pa) > len(pb):
        return 1
    return 0


def parse_duration(text):
    from fractions import Fraction

    if not isinstance(text, str) or text == '':
        raise ValueError("Invalid input")

    sign = 1
    s = text
    if s[0] == '-':
        sign = -1
        s = s[1:]

    if s == '':
        raise ValueError("Empty after sign")

    unit_order = {'w': 0, 'd': 1, 'h': 2, 'm': 3, 's': 4}
    unit_seconds = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}

    def is_digit(c):
        return '0' <= c <= '9'

    parts = []
    i = 0
    n = len(s)
    while i < n:
        j = i
        while j < n and is_digit(s[j]):
            j += 1
        if j == i:
            raise ValueError("No digits")
        int_str = s[i:j]
        if len(int_str) > 1 and int_str[0] == '0':
            raise ValueError("Leading zero")

        frac_str = None
        if j < n and s[j] == '.':
            k = j + 1
            while k < n and is_digit(s[k]):
                k += 1
            if k == j + 1:
                raise ValueError("Empty fraction")
            frac_str = s[j + 1:k]
            j = k

        if j >= n:
            raise ValueError("Missing unit")

        unit = s[j]
        if unit not in unit_seconds:
            raise ValueError("Invalid unit")

        parts.append((int_str, frac_str, unit))
        i = j + 1

    if not parts:
        raise ValueError("No parts")

    for p in parts[:-1]:
        if p[1] is not None:
            raise ValueError("Fraction in non-last part")

    last_idx = -1
    for _, _, u in parts:
        idx = unit_order[u]
        if idx <= last_idx:
            raise ValueError("Units not strictly descending")
        last_idx = idx

    total = Fraction(0)
    for int_str, frac_str, unit in parts:
        if frac_str is not None:
            value = Fraction(int(int_str + frac_str), 10 ** len(frac_str))
        else:
            value = Fraction(int(int_str))
        total += value * unit_seconds[unit]

    total = total * sign

    if total == 0:
        return 0
    s_sign = 1 if total > 0 else -1
    abs_t = abs(total)
    int_part = abs_t.numerator // abs_t.denominator
    frac = abs_t - int_part
    if frac >= Fraction(1, 2):
        int_part += 1
    return s_sign * int_part


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    items = sorted(intervals, key=lambda x: (x[0], x[1]))
    out = [[items[0][0], items[0][1]]]
    for iv in items[1:]:
        s, e = iv[0], iv[1]
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
