def compare_semver(a, b):
    def parse(v):
        if '+' in v:
            v = v.split('+')[0]
        if '-' in v:
            main, pre = v.split('-', 1)
            pre_parts = pre.split('.')
        else:
            main = v
            pre_parts = None
        parts = list(map(int, main.split('.')))
        return parts, pre_parts
    
    def compare_pre(a_pre, b_pre):
        if a_pre is None and b_pre is None:
            return 0
        if a_pre is None:
            return 1
        if b_pre is None:
            return -1
        for ap, bp in zip(a_pre, b_pre):
            a_num = ap.isdigit()
            b_num = bp.isdigit()
            if a_num and b_num:
                ai, bi = int(ap), int(bp)
                if ai < bi:
                    return -1
                if ai > bi:
                    return 1
            elif a_num:
                return -1
            elif b_num:
                return 1
            else:
                if ap < bp:
                    return -1
                if ap > bp:
                    return 1
        if len(a_pre) < len(b_pre):
            return -1
        if len(a_pre) > len(b_pre):
            return 1
        return 0
    
    a_main, a_pre = parse(a)
    b_main, b_pre = parse(b)
    
    for av, bv in zip(a_main, b_main):
        if av < bv:
            return -1
        if av > bv:
            return 1
    return compare_pre(a_pre, b_pre)


def parse_duration(text):
    if not text:
        raise ValueError("Empty input")
    
    negative = False
    if text.startswith('-'):
        negative = True
        text = text[1:]
    
    if not text:
        raise ValueError("Empty after minus")
    
    units = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    unit_order = ['w', 'd', 'h', 'm', 's']
    
    total = 0.0
    pos = 0
    last_unit_idx = -1
    
    while pos < len(text):
        start = pos
        if pos < len(text) and text[pos] == '0':
            if pos + 1 < len(text) and text[pos + 1].isdigit():
                raise ValueError("Leading zero")
            pos += 1
        else:
            if not (pos < len(text) and text[pos].isdigit()):
                raise ValueError("Expected digit")
            while pos < len(text) and text[pos].isdigit():
                pos += 1
        
        has_fraction = False
        if pos < len(text) and text[pos] == '.':
            has_fraction = True
            pos += 1
            if not (pos < len(text) and text[pos].isdigit()):
                raise ValueError("Invalid fraction")
            while pos < len(text) and text[pos].isdigit():
                pos += 1
        
        num_str = text[start:pos]
        num = float(num_str)
        
        if pos >= len(text) or text[pos] not in units:
            raise ValueError("Invalid or missing unit")
        
        unit = text[pos]
        pos += 1
        
        unit_idx = unit_order.index(unit)
        if unit_idx <= last_unit_idx:
            raise ValueError("Units not in descending order or repeated")
        last_unit_idx = unit_idx
        
        if has_fraction and pos < len(text):
            raise ValueError("Fraction only allowed in last part")
        
        total += num * units[unit]
    
    if last_unit_idx == -1:
        raise ValueError("No parts found")
    
    if total >= 0:
        result = int(total + 0.5)
    else:
        result = -int(-total + 0.5)
    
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
    
    sorted_intervals = sorted([list(iv) for iv in intervals])
    
    out = [sorted_intervals[0]]
    for s, e in sorted_intervals[1:]:
        if s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
