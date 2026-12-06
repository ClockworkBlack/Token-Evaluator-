import math
import re
from fractions import Fraction


def _split_semver(v):
    core_pre = v.split("+", 1)[0]
    if "-" in core_pre:
        core, pre = core_pre.split("-", 1)
    else:
        core, pre = core_pre, None
    return [int(x) for x in core.split(".")], pre


def _cmp_ident(x, y):
    xn = x.isdigit()
    yn = y.isdigit()
    if xn and yn:
        ix, iy = int(x), int(y)
        return (ix > iy) - (ix < iy)
    if xn:
        return -1
    if yn:
        return 1
    return (x > y) - (x < y)


def compare_semver(a, b):
    ca, pa = _split_semver(a)
    cb, pb = _split_semver(b)
    if ca != cb:
        return -1 if ca < cb else 1
    if pa is None and pb is None:
        return 0
    if pa is None:
        return 1
    if pb is None:
        return -1
    ids_a = pa.split(".")
    ids_b = pb.split(".")
    for x, y in zip(ids_a, ids_b):
        c = _cmp_ident(x, y)
        if c:
            return c
    if len(ids_a) == len(ids_b):
        return 0
    return -1 if len(ids_a) < len(ids_b) else 1


_UNITS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_UNIT_ORDER = ["w", "d", "h", "m", "s"]
_PART = re.compile(r"(0|[1-9][0-9]*)(\.[0-9]+)?([wdhms])")


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("duration must be a string")
    s = text
    neg = False
    if s.startswith("-"):
        neg = True
        s = s[1:]
    if not s:
        raise ValueError("empty duration")
    n = len(s)
    pos = 0
    last_idx = -1
    total = Fraction(0)
    while pos < n:
        m = _PART.match(s, pos)
        if not m:
            raise ValueError("invalid duration part")
        frac, unit = m.group(2), m.group(3)
        if frac is not None and m.end() != n:
            raise ValueError("only the last part may have a fraction")
        idx = _UNIT_ORDER.index(unit)
        if idx <= last_idx:
            raise ValueError("units must be strictly descending and unique")
        last_idx = idx
        value = Fraction(m.group(0)[:-1])
        total += value * _UNITS[unit]
        pos = m.end()
    result = math.floor(total + Fraction(1, 2))
    result = int(result)
    return -result if neg else result


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    items = sorted(([s, e] for s, e in intervals), key=lambda iv: iv[0])
    out = [items[0]]
    for s, e in items[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 6}
