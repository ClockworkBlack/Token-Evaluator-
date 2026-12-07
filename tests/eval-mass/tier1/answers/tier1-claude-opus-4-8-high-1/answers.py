from fractions import Fraction
import re


def compare_semver(a, b):
    def parse(v):
        core = v
        if '+' in core:
            core = core[:core.index('+')]
        pre = None
        if '-' in core:
            idx = core.index('-')
            pre = core[idx + 1:]
            core = core[:idx]
        major, minor, patch = (int(x) for x in core.split('.'))
        return (major, minor, patch, pre)

    am = parse(a)
    bm = parse(b)
    for x, y in zip(am[:3], bm[:3]):
        if x < y:
            return -1
        if x > y:
            return 1

    ap, bp = am[3], bm[3]
    if ap is None and bp is None:
        return 0
    if ap is None:
        return 1
    if bp is None:
        return -1

    ai = ap.split('.')
    bi = bp.split('.')
    for x, y in zip(ai, bi):
        xn = x.isdigit()
        yn = y.isdigit()
        if xn and yn:
            xv, yv = int(x), int(y)
            if xv < yv:
                return -1
            if xv > yv:
                return 1
        elif xn and not yn:
            return -1
        elif yn and not xn:
            return 1
        else:
            if x < y:
                return -1
            if x > y:
                return 1
    if len(ai) < len(bi):
        return -1
    if len(ai) > len(bi):
        return 1
    return 0


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("invalid duration")
    s = text
    neg = False
    if s.startswith('-'):
        neg = True
        s = s[1:]
    if not s:
        raise ValueError("invalid duration")

    part_re = re.compile(r'(0|[1-9]\d*)(\.\d+)?([wdhms])')
    weights = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    order = {'w': 0, 'd': 1, 'h': 2, 'm': 3, 's': 4}

    pos = 0
    parts = []
    while pos < len(s):
        m = part_re.match(s, pos)
        if not m or m.start() != pos:
            raise ValueError("invalid duration")
        parts.append(m)
        pos = m.end()

    if not parts:
        raise ValueError("invalid duration")

    last_idx = -1
    for i, m in enumerate(parts):
        intpart, frac, unit = m.group(1), m.group(2), m.group(3)
        if frac is not None and i != len(parts) - 1:
            raise ValueError("invalid duration")
        oi = order[unit]
        if oi <= last_idx:
            raise ValueError("invalid duration")
        last_idx = oi

    total = Fraction(0)
    for m in parts:
        intpart, frac, unit = m.group(1), m.group(2), m.group(3)
        numstr = intpart + (frac or '')
        total += Fraction(numstr) * weights[unit]

    if neg:
        total = -total

    n = total.numerator
    d = total.denominator
    sign = -1 if n < 0 else 1
    n_abs = abs(n)
    q, r = divmod(n_abs, d)
    if 2 * r >= d:
        q += 1
    return sign * q


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    ivs = sorted([list(x) for x in intervals])
    if not ivs:
        return []
    out = [list(ivs[0])]
    for s, e in ivs[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
