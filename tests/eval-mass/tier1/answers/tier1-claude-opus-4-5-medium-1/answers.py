import re


def compare_semver(a: str, b: str) -> int:
    def parse(v):
        v = v.split('+')[0]
        if '-' in v:
            main, pre = v.split('-', 1)
            pre_parts = pre.split('.')
        else:
            main = v
            pre_parts = None
        major, minor, patch = map(int, main.split('.'))
        return (major, minor, patch, pre_parts)
    
    def cmp_prerelease(a_pre, b_pre):
        if a_pre is None and b_pre is None:
            return 0
        if a_pre is None:
            return 1
        if b_pre is None:
            return -1
        for a_id, b_id in zip(a_pre, b_pre):
            a_num = a_id.isdigit()
            b_num = b_id.isdigit()
            if a_num and b_num:
                a_int, b_int = int(a_id), int(b_id)
                if a_int != b_int:
                    return -1 if a_int < b_int else 1
            elif a_num:
                return -1
            elif b_num:
                return 1
            else:
                if a_id != b_id:
                    return -1 if a_id < b_id else 1
        if len(a_pre) != len(b_pre):
            return -1 if len(a_pre) < len(b_pre) else 1
        return 0
    
    a_maj, a_min, a_patch, a_pre = parse(a)
    b_maj, b_min, b_patch, b_pre = parse(b)
    
    if (a_maj, a_min, a_patch) != (b_maj, b_min, b_patch):
        return -1 if (a_maj, a_min, a_patch) < (b_maj, b_min, b_patch) else 1
    
    return cmp_prerelease(a_pre, b_pre)


def parse_duration(text: str) -> int:
    if not text:
        raise ValueError("Empty string")
    
    negative = False
    if text.startswith('-'):
        negative = True
        text = text[1:]
    
    if not text:
        raise ValueError("Only negative sign")
    
    units = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    unit_order = ['w', 'd', 'h', 'm', 's']
    
    total = 0.0
    last_unit_idx = -1
    i = 0
    pattern = re.compile(r'^(\d+)(?:\.(\d+))?([wdhms])')
    
    parts_found = 0
    while i < len(text):
        match = pattern.match(text[i:])
        if not match:
            raise ValueError(f"Invalid format at position {i}")
        
        int_part, frac_part, unit = match.groups()
        
        if len(int_part) > 1 and int_part[0] == '0':
            raise ValueError("Leading zeros not allowed")
        
        unit_idx = unit_order.index(unit)
        if unit_idx <= last_unit_idx:
            raise ValueError("Units must be in strictly descending order")
        last_unit_idx = unit_idx
        
        if frac_part is not None:
            remaining = text[i + len(int_part) + 1 + len(frac_part) + 1:]
            if remaining:
                raise ValueError("Only last part may have fraction")
            value = float(f"{int_part}.{frac_part}")
        else:
            value = float(int_part)
        
        total += value * units[unit]
        i += len(match.group(0))
        parts_found += 1
    
    if parts_found == 0:
        raise ValueError("No parts found")
    
    if total >= 0:
        result = int(total + 0.5)
    else:
        result = -int(-total + 0.5)
    
    return -result if negative else result


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    
    sorted_intervals = sorted([list(iv) for iv in intervals])
    
    out = [sorted_intervals[0]]
    for s, e in sorted_intervals[1:]:
        if s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
