import re
from decimal import Decimal, ROUND_HALF_UP


def _semver_split(v):
    build = None
    if "+" in v:
        v, build = v.split("+", 1)
    pre = None
    if "-" in v:
        i = v.index("-")
        v, pre = v[:i], v[i + 1:]
    major, minor, patch = (int(x) for x in v.split("."))
    return (major, minor, patch), pre


def compare_semver(a, b):
    (ca, pa) = _semver_split(a.strip())
    (cb, pb) = _semver_split(b.strip())
    if ca != cb:
        return -1 if ca < cb else 1
    if pa is None and pb is None:
        return 0
    if pa is None:
        return 1
    if pb is None:
        return -1
    ia = pa.split(".")
    ib = pb.split(".")
    for x, y in zip(ia, ib):
        xn = x.isdigit()
        yn = y.isdigit()
        if xn and yn:
            if int(x) != int(y):
                return -1 if int(x) < int(y) else 1
        elif xn != yn:
            return -1 if xn else 1
        else:
            if x != y:
                return -1 if x < y else 1
    if len(ia) != len(ib):
        return -1 if len(ia) < len(ib) else 1
    return 0


_PART = re.compile(r"(0|[1-9][0-9]*)(\.[0-9]+)?([wdhms])")
_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_ORDER = "wdhms"


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("invalid duration")
    s = text
    neg = False
    if s.startswith("-"):
        neg = True
        s = s[1:]
    if not s:
        raise ValueError("invalid duration")
    pos = 0
    total = Decimal(0)
    last_order = -1
    seen_fraction = False
    count = 0
    while pos < len(s):
        m = _PART.match(s, pos)
        if m is None or m.start() != pos:
            raise ValueError("invalid duration")
        if seen_fraction:
            raise ValueError("invalid duration")
        num, frac, unit = m.group(1), m.group(2), m.group(3)
        order = _ORDER.index(unit)
        if order <= last_order:
            raise ValueError("invalid duration")
        last_order = order
        if frac:
            seen_fraction = True
            value = Decimal(num + frac)
        else:
            value = Decimal(num)
        total += value * _UNIT_SECONDS[unit]
        pos = m.end()
        count += 1
    if count == 0:
        raise ValueError("invalid duration")
    result = int(total.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return -result if neg else result


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    items = sorted([list(iv) for iv in intervals], key=lambda iv: (iv[0], iv[1]))
    out = [list(items[0])]
    for s, e in items[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
