import re

def compare_semver(a, b):
    def parse(v):
        build = ''
        if '+' in v:
            v, build = v.split('+', 1)
        pre = ''
        if '-' in v:
            core, pre = v.split('-', 1)
        else:
            core = v
        nums = tuple(int(x) for x in core.split('.'))
        return nums, pre

    (na, pa), (nb, pb) = parse(a), parse(b)
    if na < nb: return -1
    if na > nb: return 1
    if pa == pb: return 0
    if pa == '': return 1
    if pb == '': return -1
    ia, ib = pa.split('.'), pb.split('.')
    for x, y in zip(ia, ib):
        xn, yn = x.isdigit(), y.isdigit()
        if xn and yn:
            xi, yi = int(x), int(y)
            if xi != yi: return -1 if xi < yi else 1
        elif xn and not yn:
            return -1
        elif yn and not xn:
            return 1
        else:
            if x != y: return -1 if x < y else 1
    if len(ia) < len(ib): return -1
    if len(ia) > len(ib): return 1
    return 0


def parse_duration(text):
    if not isinstance(text, str) or text == '':
        raise ValueError("invalid duration")
    neg = False
    s = text
    if s.startswith('-'):
        neg = True
        s = s[1:]
    if not s:
        raise ValueError("invalid duration")
    pattern = re.compile(r'(0|[1-9]\d*)(?:\.(\d+))?([wdhms])')
    pos = 0
    units_order = ['w', 'd', 'h', 'm', 's']
    last_idx = -1
    seconds_per = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    parts = []
    while pos < len(s):
        m = pattern.match(s, pos)
        if not m or m.start() != pos:
            raise ValueError("invalid duration")
        parts.append(m)
        pos = m.end()
    if not parts:
        raise ValueError("invalid duration")
    for i, m in enumerate(parts):
        intpart, frac, unit = m.group(1), m.group(2), m.group(3)
        idx = units_order.index(unit)
        if idx <= last_idx:
            raise ValueError("invalid duration")
        last_idx = idx
        if frac is not None and i != len(parts) - 1:
            raise ValueError("invalid duration")
    total = 0.0
    for m in parts:
        intpart, frac, unit = m.group(1), m.group(2), m.group(3)
        val = float(intpart)
        if frac is not None:
            val += int(frac) / (10 ** len(frac))
        total += val * seconds_per[unit]
    import math
    if total - math.floor(total) == 0.5:
        rounded = int(math.floor(total)) + 1
    else:
        rounded = int(math.floor(total + 0.5))
    if neg:
        rounded = -rounded
    return rounded


def merge_intervals(intervals):
    if not intervals:
        return []
    items = sorted([[s, e] for s, e in intervals])
    out = [items[0]]
    for s, e in items[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
