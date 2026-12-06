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
        return [int(x) for x in core.split(".")], pre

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
            return -1 if int(x) < int(y) else 1
        if xn:
            return -1
        if yn:
            return 1
        return -1 if x < y else 1
    if len(pa) == len(pb):
        return 0
    return -1 if len(pa) < len(pb) else 1


_NUM = r"(?:0|[1-9][0-9]*)"
_PART = re.compile(r"(" + _NUM + r")(?:\.([0-9]+))?([wdhms])")
_UNITS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_ORDER = "wdhms"


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("not a string")
    s = text
    neg = False
    if s.startswith("-"):
        neg = True
        s = s[1:]
    if not s:
        raise ValueError("empty duration")
    pos = 0
    total = Fraction(0)
    last_idx = -1
    had_fraction = False
    while pos < len(s):
        if had_fraction:
            raise ValueError("fraction only allowed in last part")
        m = _PART.match(s, pos)
        if not m:
            raise ValueError("invalid duration")
        whole, frac, unit = m.groups()
        idx = _ORDER.index(unit)
        if idx <= last_idx:
            raise ValueError("units out of order or repeated")
        last_idx = idx
        value = Fraction(int(whole))
        if frac is not None:
            value += Fraction(int(frac), 10 ** len(frac))
            had_fraction = True
        total += value * _UNITS[unit]
        pos = m.end()
    # round half away from zero
    n = int(total + Fraction(1, 2)) if total >= 0 else -int(-total + Fraction(1, 2))
    return -n if neg else n


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    items = sorted((iv[0], iv[1]) for iv in intervals)
    out = [[items[0][0], items[0][1]]]
    for s, e in items[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
