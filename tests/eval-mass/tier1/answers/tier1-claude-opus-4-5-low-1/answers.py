import re

def compare_semver(a, b):
    def parse(v):
        v = v.split('+')[0]
        if '-' in v:
            core, pre = v.split('-', 1)
            pre = pre.split('.')
        else:
            core, pre = v, None
        major, minor, patch = map(int, core.split('.'))
        return (major, minor, patch, pre)
    
    def cmp_pre(a_pre, b_pre):
        if a_pre is None and b_pre is None:
            return 0
        if a_pre is None:
            return 1
        if b_pre is None:
            return -1
        for a_id, b_id in zip(a_pre, b_pre):
            a_num, b_num = a_id.isdigit(), b_id.isdigit()
            if a_num and b_num:
                diff = int(a_id) - int(b_id)
                if diff != 0:
                    return 1 if diff > 0 else -1
            elif a_num:
                return -1
            elif b_num:
                return 1
            else:
                if a_id < b_id: return -1
                if a_id > b_id: return 1
        if len(a_pre) < len(b_pre): return -1
        if len(a_pre) > len(b_pre): return 1
        return 0
    
    a_maj, a_min, a_patch, a_pre = parse(a)
    b_maj, b_min, b_patch, b_pre = parse(b)
    if (a_maj, a_min, a_patch) < (b_maj, b_min, b_patch): return -1
    if (a_maj, a_min, a_patch) > (b_maj, b_min, b_patch): return 1
    return cmp_pre(a_pre, b_pre)


def parse_duration(text):
    if not text:
        raise ValueError("Empty string")
    
    negative = text.startswith('-')
    if negative:
        text = text[1:]
    if not text:
        raise ValueError("Only minus sign")
    
    units = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    unit_order = 'wdhms'
    total = 0.0
    last_unit_idx = -1
    pattern = re.compile(r'^(\d+(?:\.\d+)?)([wdhms])')
    
    while text:
        match = pattern.match(text)
        if not match:
            raise ValueError(f"Invalid format")
        
        num_str, unit = match.groups()
        int_part = num_str.split('.')[0]
        if len(int_part) > 1 and int_part[0] == '0':
            raise ValueError("Leading zeros")
        
        if '.' in num_str:
            if text[match.end():]:
                raise ValueError("Fraction not in last part")
            parts = num_str.split('.')
            if len(parts) != 2 or not parts[0] or not parts[1]:
                raise ValueError("Invalid fraction format")
        
        unit_idx = unit_order.index(unit)
        if unit_idx <= last_unit_idx:
            raise ValueError("Units not in descending order")
        last_unit_idx = unit_idx
        
        total += float(num_str) * units[unit]
        text = text[match.end():]
    
    result = int(total + 0.5)
    return -result if negative else result


def merge_intervals(intervals):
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
