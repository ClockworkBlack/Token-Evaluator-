import re
from functools import cmp_to_key


def compare_semver(a, b):
    def parse(v):
        # Split build metadata first (ignored)
        v = v.split('+')[0]
        # Split pre-release
        parts = v.split('-', 1)
        core = parts[0]
        pre = parts[1] if len(parts) > 1 else None
        major, minor, patch = (int(x) for x in core.split('.'))
        return (major, minor, patch), pre

    def cmp_pre(pa, pb):
        # No pre-release has higher precedence
        if pa is None and pb is None:
            return 0
        if pa is None:
            return 1
        if pb is None:
            return -1
        ids_a = pa.split('.')
        ids_b = pb.split('.')
        for ia, ib in zip(ids_a, ids_b):
            a_num = ia.isdigit()
            b_num = ib.isdigit()
            if a_num and b_num:
                diff = int(ia) - int(ib)
                if diff != 0:
                    return 1 if diff > 0 else -1
            elif a_num:
                return -1
            elif b_num:
                return 1
            else:
                if ia < ib:
                    return -1
                if ia > ib:
                    return 1
        la, lb = len(ids_a), len(ids_b)
        if la < lb:
            return -1
        if la > lb:
            return 1
        return 0

    (ma, na, pa), prea = parse(a)
    (mb, nb, pb), preb = parse(b)
    for va, vb in [(ma, mb), (na, nb), (pa, pb)]:
        if va < vb:
            return -1
        if va > vb:
            return 1
    return cmp_pre(prea, preb)


def parse_duration(text):
    if not text:
        raise ValueError("empty")
    
    negative = False
    s = text
    if s.startswith('-'):
        negative = True
        s = s[1:]
    if not s:
        raise ValueError("no content after sign")
    
    units = [('w', 7*24*3600), ('d', 86400), ('h', 3600), ('m', 60), ('s', 1)]
    unit_order = [u for u, _ in units]
    unit_map = dict(units)
    
    # Parse parts
    pattern = re.fullmatch(r'((?:\d+[wdhms])*(?:\d+(?:\.\d+)?[wdhms]))', s)
    # Actually let's do manual parsing
    
    parts = []
    i = 0
    while i < len(s):
        # Read number
        j = i
        while j < len(s) and s[j].isdigit():
            j += 1
        if j == i:
            raise ValueError(f"expected digit at {i}")
        int_part = s[i:j]
        # Check no leading zeros
        if len(int_part) > 1 and int_part[0] == '0':
            raise ValueError("leading zero")
        
        frac_part = None
        if j < len(s) and s[j] == '.':
            # fractional
            j += 1
            k = j
            while k < len(s) and s[k].isdigit():
                k += 1
            if k == j:
                raise ValueError("empty fraction")
            frac_part = s[j:k]
            j = k
        
        # unit
        if j >= len(s) or s[j] not in unit_map:
            raise ValueError(f"expected unit at {j}")
        unit = s[j]
        j += 1
        
        parts.append((int_part, frac_part, unit))
        i = j
    
    if not parts:
        raise ValueError("no parts")
    
    # Validate: fraction only on last part
    for idx, (ip, fp, u) in enumerate(parts):
        if fp is not None and idx != len(parts) - 1:
            raise ValueError("fraction only allowed on last part")
    
    # Validate unit order
    last_idx = -1
    for ip, fp, u in parts:
        idx = unit_order.index(u)
        if idx <= last_idx:
            raise ValueError("units out of order or repeated")
        last_idx = idx
    
    # Compute total seconds
    total = 0.0
    for ip, fp, u in parts:
        if fp is not None:
            val = float(ip + '.' + fp)
        else:
            val = float(ip)
        total += val * unit_map[u]
    
    # Round half away from zero
    import math
    result = math.floor(abs(total) + 0.5)
    if negative:
        result = -result
    return result


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    sorted_intervals = sorted(intervals)
    out = [list(sorted_intervals[0])]
    for s, e in sorted_intervals[1:]:
        if s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
