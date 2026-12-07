import re
from fractions import Fraction


def compare_semver(a, b):
    """Compare two SemVer 2.0.0 strings; return -1, 0 or 1 by precedence."""
    def parse(v):
        plus = v.find('+')          # strip build metadata (ignored)
        if plus != -1:
            v = v[:plus]
        dash = v.find('-')          # first '-' separates core and pre-release
        if dash != -1:
            core, pre = v[:dash], v[dash + 1:]
        else:
            core, pre = v, None
        major, minor, patch = core.split('.')
        return int(major), int(minor), int(patch), pre

    def is_num(s):
        return s != '' and all(c in '0123456789' for c in s)

    ma = parse(a)
    mb = parse(b)
    for i in range(3):
        if ma[i] < mb[i]:
            return -1
        if ma[i] > mb[i]:
            return 1

    pa, pb = ma[3], mb[3]
    if pa is None and pb is None:
        return 0
    if pa is None:          # no pre-release has higher precedence
        return 1
    if pb is None:
        return -1

    ida = pa.split('.')
    idb = pb.split('.')
    for x, y in zip(ida, idb):
        nx, ny = is_num(x), is_num(y)
        if nx and ny:
            ix, iy = int(x), int(y)
            if ix < iy:
                return -1
            if ix > iy:
                return 1
        elif nx and not ny:     # numeric < alphanumeric
            return -1
        elif ny and not nx:
            return 1
        else:
            if x < y:
                return -1
            if x > y:
                return 1
    if len(ida) < len(idb):     # larger set of fields wins
        return -1
    if len(ida) > len(idb):
        return 1
    return 0


def parse_duration(text):
    """Convert a duration string to whole seconds (half away from zero)."""
    if not isinstance(text, str):
        raise ValueError("invalid input")
    s = text
    neg = False
    if s.startswith('-'):
        neg = True
        s = s[1:]
    if s == '':
        raise ValueError("empty")

    part_re = re.compile(r'(0|[1-9][0-9]*)(\.[0-9]+)?([wdhms])')
    order = {'w': 0, 'd': 1, 'h': 2, 'm': 3, 's': 4}
    secs = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}

    parts = []
    pos = 0
    n = len(s)
    while pos < n:
        m = part_re.match(s, pos)
        if m is None:
            raise ValueError("invalid duration")
        parts.append(m)
        pos = m.end()

    prev = -1
    total = Fraction(0)
    last = len(parts) - 1
    for i, m in enumerate(parts):
        unit = m.group(3)
        frac = m.group(2)
        o = order[unit]
        if o <= prev:                       # strictly descending, each once
            raise ValueError("bad unit order")
        prev = o
        if frac is not None and i != last:  # fraction only on last part
            raise ValueError("fraction not on last part")
        numstr = m.group(1) + (frac or '')
        total += Fraction(numstr) * secs[unit]

    floor = total.numerator // total.denominator
    rem = total - floor
    if rem > Fraction(1, 2):
        result = floor + 1
    elif rem < Fraction(1, 2):
        result = floor
    else:
        result = floor + 1                  # half away from zero
    if neg:
        result = -result
    return result


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    items = sorted((list(iv) for iv in intervals), key=lambda p: (p[0], p[1]))
    out = [list(items[0])]
    for s, e in items[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
