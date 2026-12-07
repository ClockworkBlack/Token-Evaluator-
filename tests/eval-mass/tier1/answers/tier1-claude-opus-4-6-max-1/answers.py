import math


def compare_semver(a, b):
    def parse(v):
        if '+' in v:
            v = v[:v.index('+')]
        parts = v.split('-', 1)
        core = parts[0]
        pre = parts[1] if len(parts) > 1 else None
        maj, min_, pat = core.split('.')
        return int(maj), int(min_), int(pat), pre

    def cmp_pre(a_pre, b_pre):
        if a_pre is None and b_pre is None:
            return 0
        if a_pre is None:
            return 1
        if b_pre is None:
            return -1
        a_ids = a_pre.split('.')
        b_ids = b_pre.split('.')
        for ai, bi in zip(a_ids, b_ids):
            a_num = ai.isdigit()
            b_num = bi.isdigit()
            if a_num and b_num:
                d = int(ai) - int(bi)
                if d != 0:
                    return -1 if d < 0 else 1
            elif a_num:
                return -1
            elif b_num:
                return 1
            else:
                if ai < bi:
                    return -1
                elif ai > bi:
                    return 1
        if len(a_ids) < len(b_ids):
            return -1
        elif len(a_ids) > len(b_ids):
            return 1
        return 0

    a_maj, a_min, a_pat, a_pre = parse(a)
    b_maj, b_min, b_pat, b_pre = parse(b)
    for av, bv in [(a_maj, b_maj), (a_min, b_min), (a_pat, b_pat)]:
        if av < bv:
            return -1
        elif av > bv:
            return 1
    return cmp_pre(a_pre, b_pre)


def parse_duration(text):
    if not text:
        raise ValueError
    s = text
    negative = False
    if s[0] == '-':
        negative = True
        s = s[1:]
    if not s:
        raise ValueError
    units = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    order = 'wdhms'
    total = 0.0
    last_idx = -1
    i = 0
    count = 0
    while i < len(s):
        if not ('0' <= s[i] <= '9'):
            raise ValueError
        j = i
        while i < len(s) and '0' <= s[i] <= '9':
            i += 1
        int_part = s[j:i]
        if len(int_part) > 1 and int_part[0] == '0':
            raise ValueError
        has_frac = False
        frac_part = ''
        if i < len(s) and s[i] == '.':
            has_frac = True
            i += 1
            if i >= len(s) or not ('0' <= s[i] <= '9'):
                raise ValueError
            frac_start = i
            while i < len(s) and '0' <= s[i] <= '9':
                i += 1
            frac_part = s[frac_start:i]
        if i >= len(s) or s[i] not in units:
            raise ValueError
        u = s[i]
        i += 1
        uid = order.index(u)
        if uid <= last_idx:
            raise ValueError
        last_idx = uid
        if has_frac and i < len(s):
            raise ValueError
        num = float(int_part + '.' + frac_part) if has_frac else int(int_part)
        total += num * units[u]
        count += 1
    if count == 0:
        raise ValueError
    if negative:
        total = -total
    if total >= 0:
        return math.floor(total + 0.5)
    else:
        return math.ceil(total - 0.5)


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    s = sorted(intervals)
    out = [list(s[0])]
    for start, end in s[1:]:
        if start <= out[-1][1]:
            out[-1][1] = max(out[-1][1], end)
        else:
            out.append([start, end])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
