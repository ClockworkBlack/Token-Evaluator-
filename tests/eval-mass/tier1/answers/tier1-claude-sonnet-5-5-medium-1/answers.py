import re
from fractions import Fraction


def compare_semver(a, b):
    def parse(v):
        v = v.split("+", 1)[0]
        if "-" in v:
            core, pre = v.split("-", 1)
            pre = pre.split(".")
        else:
            core, pre = v, None
        return tuple(int(x) for x in core.split(".")), pre

    ca, pa = parse(a)
    cb, pb = parse(b)
    if ca != cb:
        return -1 if ca < cb else 1
    if pa is None and pb is None:
        return 0
    if pa is None:
        return 1
    if pb is None:
        return -1
    for x, y in zip(pa, pb):
        if x == y:
            continue
        xn, yn = x.isdigit(), y.isdigit()
        if xn and yn:
            xi, yi = int(x), int(y)
            if xi != yi:
                return -1 if xi < yi else 1
        elif xn:
            return -1
        elif yn:
            return 1
        else:
            return -1 if x < y else 1
    if len(pa) == len(pb):
        return 0
    return -1 if len(pa) < len(pb) else 1


_PART = re.compile(r"((?:0|[1-9][0-9]*)(?:\.[0-9]+)?)([wdhms])")
_UNITS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_ORDER = "wdhms"


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("invalid duration")
    neg = text.startswith("-")
    body = text[1:] if neg else text
    if not body:
        raise ValueError("invalid duration")
    pos = 0
    last_idx = -1
    total = Fraction(0)
    parts = []
    while pos < len(body):
        m = _PART.match(body, pos)
        if not m:
            raise ValueError("invalid duration")
        parts.append((m.group(1), m.group(2)))
        pos = m.end()
    for i, (num, unit) in enumerate(parts):
        idx = _ORDER.index(unit)
        if idx <= last_idx:
            raise ValueError("invalid duration")
        last_idx = idx
        if "." in num and i != len(parts) - 1:
            raise ValueError("invalid duration")
        total += Fraction(num) * _UNITS[unit]
    rounded = (total * 2 + 1) // 2  # floor(total + 1/2), total >= 0
    rounded = int(rounded)
    return -rounded if neg else rounded


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    items = sorted(([iv[0], iv[1]] for iv in intervals), key=lambda x: (x[0], x[1]))
    out = [items[0]]
    for s, e in items[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
