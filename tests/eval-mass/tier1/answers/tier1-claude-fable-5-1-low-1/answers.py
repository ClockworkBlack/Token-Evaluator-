import re
from fractions import Fraction


def compare_semver(a, b):
    def split(v):
        v = v.split("+", 1)[0]
        if "-" in v:
            core, pre = v.split("-", 1)
            pre = pre.split(".")
        else:
            core, pre = v, []
        return [int(x) for x in core.split(".")], pre

    ca, pa = split(a)
    cb, pb = split(b)
    if ca != cb:
        return -1 if ca < cb else 1
    if not pa and not pb:
        return 0
    if not pa:
        return 1
    if not pb:
        return -1
    for x, y in zip(pa, pb):
        xn, yn = x.isdigit(), y.isdigit()
        if xn and yn:
            if int(x) != int(y):
                return -1 if int(x) < int(y) else 1
        elif xn:
            return -1
        elif yn:
            return 1
        elif x != y:
            return -1 if x < y else 1
    if len(pa) != len(pb):
        return -1 if len(pa) < len(pb) else 1
    return 0


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("not a string")
    s = text
    neg = False
    if s.startswith("-"):
        neg = True
        s = s[1:]
    if not re.fullmatch(r"(?:(?:0|[1-9][0-9]*)[wdhms])*(?:0|[1-9][0-9]*)(?:\.[0-9]+)?[wdhms]", s):
        raise ValueError("invalid duration: %r" % text)
    parts = re.findall(r"((?:0|[1-9][0-9]*)(?:\.[0-9]+)?)([wdhms])", s)
    order = {"w": 0, "d": 1, "h": 2, "m": 3, "s": 4}
    mult = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
    last = -1
    total = Fraction(0)
    for num, unit in parts:
        if order[unit] <= last:
            raise ValueError("units out of order: %r" % text)
        last = order[unit]
        total += Fraction(num) * mult[unit]
    if neg:
        total = -total
    # round half away from zero
    sign = -1 if total < 0 else 1
    mag = abs(total)
    whole = mag.numerator // mag.denominator
    frac = mag - whole
    if frac >= Fraction(1, 2):
        whole += 1
    return sign * whole


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    items = sorted([s, e] for s, e in intervals)
    out = [items[0]]
    for s, e in items[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
