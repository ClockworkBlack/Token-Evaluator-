import math
import re
from fractions import Fraction


def _split_semver(v):
    v = v.split('+', 1)[0]  # build metadata does not affect precedence
    if '-' in v:
        core, pre = v.split('-', 1)
        pre_ids = pre.split('.')
    else:
        core, pre_ids = v, None
    nums = tuple(int(x) for x in core.split('.'))
    return nums, pre_ids


def _cmp_pre_ident(x, y):
    xn, yn = x.isdigit(), y.isdigit()
    if xn and yn:
        xi, yi = int(x), int(y)
        return (xi > yi) - (xi < yi)
    if xn != yn:
        # numeric identifiers have lower precedence than alphanumeric ones
        return -1 if xn else 1
    return (x > y) - (x < y)


def compare_semver(a, b):
    """Return -1, 0 or 1 according to Semantic Versioning 2.0.0 precedence."""
    na, pa = _split_semver(a)
    nb, pb = _split_semver(b)

    if na != nb:
        return -1 if na < nb else 1

    # A version without pre-release has higher precedence than one with it.
    if pa is None and pb is None:
        return 0
    if pa is None:
        return 1
    if pb is None:
        return -1

    for x, y in zip(pa, pb):
        c = _cmp_pre_ident(x, y)
        if c != 0:
            return c
    if len(pa) != len(pb):
        return -1 if len(pa) < len(pb) else 1
    return 0


def parse_duration(text):
    """Convert a duration string such as "-1w2d3h4m5s" or "1.5h" to whole seconds."""
    if not isinstance(text, str):
        raise ValueError("duration must be a string")

    neg = text.startswith('-')
    body = text[1:] if neg else text
    if not body:
        raise ValueError("empty duration")

    pattern = re.compile(r'(0|[1-9][0-9]*)(\.[0-9]+)?([wdhms])')
    seconds_per_unit = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    rank = {'w': 0, 'd': 1, 'h': 2, 'm': 3, 's': 4}

    pos = 0
    last_rank = -1
    total = Fraction(0)
    while pos < len(body):
        mt = pattern.match(body, pos)
        if mt is None:
            raise ValueError("invalid duration: %r" % text)
        num, frac, unit = mt.group(1), mt.group(2), mt.group(3)
        # Only the last part may have a fraction.
        if frac is not None and mt.end() != len(body):
            raise ValueError("invalid duration: %r" % text)
        r = rank[unit]
        if r <= last_rank:
            raise ValueError("units out of order or repeated: %r" % text)
        last_rank = r
        total += Fraction(num + (frac or '')) * seconds_per_unit[unit]
        pos = mt.end()

    # Round to nearest, halves away from zero (applied to the magnitude).
    seconds = math.floor(total + Fraction(1, 2))
    return -seconds if neg else seconds


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    out = []
    for s, e in sorted(intervals, key=lambda iv: (iv[0], iv[1])):
        if out and s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 6}   # replace with your answers
