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

    def cmp(x, y):
        return (x > y) - (x < y)

    ca, pa = parse(a)
    cb, pb = parse(b)
    if ca != cb:
        return cmp(ca, cb)
    if pa is None and pb is None:
        return 0
    if pa is None:
        return 1
    if pb is None:
        return -1
    for x, y in zip(pa, pb):
        xn, yn = x.isdigit(), y.isdigit()
        if xn and yn:
            if int(x) != int(y):
                return cmp(int(x), int(y))
        elif xn:
            return -1
        elif yn:
            return 1
        elif x != y:
            return cmp(x, y)
    return cmp(len(pa), len(pb))


_UNITS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_ORDER = "wdhms"
_NUM = r"(?:0|[1-9][0-9]*)"
_PART = r"(" + _NUM + r"(?:\.[0-9]+)?)([wdhms])"
_WHOLE = re.compile(r"(-?)((?:" + _NUM + r"(?:\.[0-9]+)?[wdhms])+)")
_PART_RE = re.compile(_PART)


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("invalid duration")
    m = _WHOLE.fullmatch(text)
    if not m:
        raise ValueError("invalid duration")
    neg = m.group(1) == "-"
    parts = _PART_RE.findall(m.group(2))
    total = Fraction(0)
    last_idx = -1
    for i, (num, unit) in enumerate(parts):
        idx = _ORDER.index(unit)
        if idx <= last_idx:
            raise ValueError("units out of order")
        last_idx = idx
        if "." in num and i != len(parts) - 1:
            raise ValueError("fraction only allowed in last part")
        total += Fraction(num) * _UNITS[unit]
    rounded = int(total + Fraction(1, 2)) if total >= 0 else -int(-total + Fraction(1, 2))
    # total is non-negative; floor via int() is correct for positive values
    return -rounded if neg else rounded


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    items = sorted(([iv[0], iv[1]] for iv in intervals), key=lambda p: (p[0], p[1]))
    out = [items[0]]
    for s, e in items[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
