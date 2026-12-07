def compare_semver(a, b):
    def parse(v):
        v = v.split('+')[0]
        if '-' in v:
            idx = v.index('-')
            core, pre = v[:idx], v[idx+1:]
        else:
            core, pre = v, None
        major, minor, patch = (int(x) for x in core.split('.'))
        return major, minor, patch, pre

    def cmp_pre(ap, bp):
        if ap is None and bp is None:
            return 0
        if ap is None:
            return 1
        if bp is None:
            return -1
        a_ids, b_ids = ap.split('.'), bp.split('.')
        for ai, bi in zip(a_ids, b_ids):
            an, bn = ai.isdigit(), bi.isdigit()
            if an and bn:
                av, bv = int(ai), int(bi)
                if av != bv:
                    return -1 if av < bv else 1
            elif an:
                return -1
            elif bn:
                return 1
            else:
                if ai != bi:
                    return -1 if ai < bi else 1
        if len(a_ids) != len(b_ids):
            return -1 if len(a_ids) < len(b_ids) else 1
        return 0

    am, ai, ap, apr = parse(a)
    bm, bi, bp, bpr = parse(b)
    for av, bv in [(am, bm), (ai, bi), (ap, bp)]:
        if av != bv:
            return -1 if av < bv else 1
    return cmp_pre(apr, bpr)


def parse_duration(text):
    import math
    if not text:
        raise ValueError
    negative = False
    s = text
    if s.startswith('-'):
        negative = True
        s = s[1:]
    if not s:
        raise ValueError
    units = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    unit_order = ['w', 'd', 'h', 'm', 's']
    total = 0.0
    last_unit_idx = -1
    found_any = False
    i = 0
    while i < len(s):
        if not s[i].isdigit():
            raise ValueError
        num_start = i
        while i < len(s) and s[i].isdigit():
            i += 1
        has_dot = False
        if i < len(s) and s[i] == '.':
            has_dot = True
            i += 1
            if i >= len(s) or not s[i].isdigit():
                raise ValueError
            while i < len(s) and s[i].isdigit():
                i += 1
        num_str = s[num_start:i]
        int_part = num_str[:num_str.index('.')] if has_dot else num_str
        if len(int_part) > 1 and int_part[0] == '0':
            raise ValueError
        if i >= len(s) or s[i] not in units:
            raise ValueError
        unit = s[i]
        i += 1
        unit_idx = unit_order.index(unit)
        if unit_idx <= last_unit_idx:
            raise ValueError
        last_unit_idx = unit_idx
        if has_dot and i < len(s):
            raise ValueError
        total += float(num_str) * units[unit]
        found_any = True
    if not found_any:
        raise ValueError
    result = math.floor(total + 0.5)
    if negative:
        result = -result
    return result


def merge_intervals(intervals):
    if not intervals:
        return []
    sorted_iv = sorted(intervals)
    out = [list(sorted_iv[0])]
    for s, e in sorted_iv[1:]:
        if s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
