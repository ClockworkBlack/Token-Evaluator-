import re

def compare_semver(a, b):
    def parse(v):
        v = v.split('+', 1)[0]
        if '-' in v:
            core, pre = v.split('-', 1)
            pre = pre.split('.')
        else:
            core, pre = v, None
        nums = [int(x) for x in core.split('.')]
        return nums, pre

    an, ap = parse(a)
    bn, bp = parse(b)
    if an != bn:
        return -1 if an < bn else 1
    if ap is None and bp is None:
        return 0
    if ap is None:
        return 1
    if bp is None:
        return -1
    for x, y in zip(ap, bp):
        xn = x.isdigit()
        yn = y.isdigit()
        if xn and yn:
            xi, yi = int(x), int(y)
            if xi != yi:
                return -1 if xi < yi else 1
        elif xn and not yn:
            return -1
        elif yn and not xn:
            return 1
        else:
            if x != y:
                return -1 if x < y else 1
    if len(ap) == len(bp):
        return 0
    return -1 if len(ap) < len(bp) else 1


def parse_duration(text):
    if not isinstance(text, str) or text == "":
        raise ValueError("invalid duration")
    neg = False
    s = text
    if s.startswith('-'):
        neg = True
        s = s[1:]
    if s == "":
        raise ValueError("invalid duration")
    part_re = re.compile(r'(0|[1-9][0-9]*)(?:\.([0-9]+))?([wdhms])')
    pos = 0
    unit_order = {'w': 0, 'd': 1, 'h': 2, 'm': 3, 's': 4}
    unit_secs = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    last_unit_idx = -1
    total = 0  # in micro-units (we'll use fractional only for last)
    frac_added = False
    # Use integer arithmetic; keep total in "half-seconds*2" scaled up
    # Instead, compute as fraction: total_scaled with denominator
    num_scaled = 0  # numerator in seconds * SCALE
    SCALE = 10**9
    while pos < len(s):
        m = part_re.match(s, pos)
        if not m or m.start() != pos:
            raise ValueError("invalid duration")
        if frac_added:
            raise ValueError("fraction must be last")
        num_str, frac_str, unit = m.group(1), m.group(2), m.group(3)
        idx = unit_order[unit]
        if idx <= last_unit_idx:
            raise ValueError("unit order")
        last_unit_idx = idx
        secs_per = unit_secs[unit]
        num_scaled += int(num_str) * secs_per * SCALE
        if frac_str is not None:
            frac_val = int(frac_str) * secs_per * SCALE // (10 ** len(frac_str))
            # exact: int(frac_str) * secs_per * SCALE / 10^len
            # Use exact division handling remainder
            denom = 10 ** len(frac_str)
            num_scaled_add = int(frac_str) * secs_per * SCALE
            num_scaled += num_scaled_add // denom
            # keep remainder for rounding
            rem = num_scaled_add - (num_scaled_add // denom) * denom
            # convert: we'll handle rounding at end using num_scaled/SCALE
            # To be precise, scale num_scaled further - simpler: redo with fractions
            frac_added = True
        pos = m.end()
    if pos != len(s):
        raise ValueError("invalid duration")
    # Recompute cleanly using Fraction for exactness
    from fractions import Fraction
    total_f = Fraction(0)
    pos = 0
    s2 = text[1:] if neg else text
    for m in part_re.finditer(s2):
        num_str, frac_str, unit = m.group(1), m.group(2), m.group(3)
        secs_per = unit_secs[unit]
        val = Fraction(int(num_str))
        if frac_str is not None:
            val += Fraction(int(frac_str), 10 ** len(frac_str))
        total_f += val * secs_per
    # Round half away from zero
    num, den = total_f.numerator, total_f.denominator
    q, r = divmod(num, den)
    if 2 * r >= den:
        q += 1
    result = q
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
    sorted_iv = sorted((list(iv) for iv in intervals), key=lambda x: (x[0], x[1]))
    out = [list(sorted_iv[0])]
    for s, e in sorted_iv[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
