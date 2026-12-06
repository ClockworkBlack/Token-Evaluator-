import re
from fractions import Fraction


def compare_semver(a, b):
    def split(v):
        v = v.split("+", 1)[0]
        if "-" in v:
            core, pre = v.split("-", 1)
            pre = pre.split(".")
        else:
            core, pre = v, None
        return tuple(int(x) for x in core.split(".")), pre

    ca, pa = split(a)
    cb, pb = split(b)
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


_UNITS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_ORDER = "wdhms"
_PART = re.compile(r"(0|[1-9][0-9]*)(?:\.([0-9]+))?([wdhms])")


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
    last_idx = -1
    total = Fraction(0)
    while pos < len(s):
        m = _PART.match(s, pos)
        if not m:
            raise ValueError("invalid duration")
        unit = m.group(3)
        idx = _ORDER.index(unit)
        if idx <= last_idx:
            raise ValueError("invalid duration")
        last_idx = idx
        pos = m.end()
        if m.group(2) is not None and pos != len(s):
            raise ValueError("invalid duration")
        val = Fraction(int(m.group(1)))
        if m.group(2) is not None:
            frac = m.group(2)
            val += Fraction(int(frac), 10 ** len(frac))
        total += val * _UNITS[unit]
    n = (total + Fraction(1, 2)).__floor__()
    return -n if neg else n


def merge_intervals(intervals):
    if not intervals:
        return []
    items = sorted(([s, e] for s, e in intervals), key=lambda x: (x[0], x[1]))
    out = [items[0][:]]
    for s, e in items[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
