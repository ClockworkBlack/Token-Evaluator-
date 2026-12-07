def compare_semver(a, b):
    import re
    pattern = r'^(\d+)\.(\d+)\.(\d+)(?:-([a-zA-Z0-9.-]+))?(?:\+[a-zA-Z0-9.-]+)?$'
    
    def parse(v):
        m = re.match(pattern, v)
        major, minor, patch, prerelease = m.groups()
        return (int(major), int(minor), int(patch), prerelease or '')
    
    a_base, a_pre = parse(a)[:3], parse(a)[3]
    b_base, b_pre = parse(b)[:3], parse(b)[3]
    
    if a_base != b_base:
        return 1 if a_base > b_base else -1
    
    if not a_pre and not b_pre:
        return 0
    if not a_pre:
        return 1
    if not b_pre:
        return -1
    
    a_ids = a_pre.split('.')
    b_ids = b_pre.split('.')
    
    for a_id, b_id in zip(a_ids, b_ids):
        a_num = a_id.isdigit()
        b_num = b_id.isdigit()
        if a_num and b_num:
            if int(a_id) != int(b_id):
                return 1 if int(a_id) > int(b_id) else -1
        else:
            if a_id != b_id:
                return 1 if a_id > b_id else -1
    
    if len(a_ids) != len(b_ids):
        return 1 if len(a_ids) > len(b_ids) else -1
    return 0


def parse_duration(text):
    import re
    import math
    
    if not text:
        raise ValueError()
    
    negative = text[0] == '-'
    if negative:
        text = text[1:]
    if not text:
        raise ValueError()
    
    unit_seconds = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    unit_order = {'w': 0, 'd': 1, 'h': 2, 'm': 3, 's': 4}
    
    total = 0.0
    last_order = -1
    pos = 0
    
    while pos < len(text):
        m = re.match(r'^([0-9]+(?:\.[0-9]+)?)(w|d|h|m|s)', text[pos:])
        if not m:
            raise ValueError()
        
        num_str, unit = m.groups()
        
        if num_str[0] == '0' and len(num_str) > 1 and num_str[1] != '.':
            raise ValueError()
        
        order = unit_order[unit]
        if order <= last_order:
            raise ValueError()
        last_order = order
        
        if '.' in num_str and pos + len(m.group(0)) < len(text):
            raise ValueError()
        
        total += float(num_str) * unit_seconds[unit]
        pos += len(m.group(0))
    
    if negative:
        total = -total
    
    if total >= 0:
        result = math.floor(total + 0.5)
    else:
        result = math.ceil(total - 0.5)
    return result


def merge_intervals(intervals):
    if not intervals:
        return []
    
    intervals.sort()
    out = [intervals[0]]
    for s, e in intervals[1:]:
        if s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
