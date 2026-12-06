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

    def cmp_pre(p, q):
        for x, y in zip(p, q):
            xn, yn = x.isdigit(), y.isdigit()
            if xn and yn:
                xi, yi = int(x), int(y)
                if xi != yi:
                    return -1 if xi < yi else 1
            elif xn:
                return -1
            elif yn:
                return 1
            elif x != y:
                return -1 if x < y else 1
        if len(p) != len(q):
            return -1 if len(p) < len(q) else 1
        return 0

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
    return cmp_pre(pa, pb)


_PART = re.compile(r"(0|[1-9][0-9]*)(?:\.([0-9]+))?([wdhms])")
_UNITS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_ORDER = "wdhms"


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("invalid duration")
    neg = False
    pos = 0
    if text.startswith("-"):
        neg = True
        pos = 1
    if pos >= len(text):
        raise ValueError("invalid duration")
    total = Fraction(0)
    last_idx = -1
    n = len(text)
    while pos < n:
        m = _PART.match(text, pos)
        if not m:
            raise ValueError("invalid duration")
        whole, frac, unit = m.group(1), m.group(2), m.group(3)
        idx = _ORDER.index(unit)
        if idx <= last_idx:
            raise ValueError("invalid duration")
        last_idx = idx
        pos = m.end()
        if frac is not None and pos != n:
            raise ValueError("invalid duration")
        val = Fraction(int(whole))
        if frac is not None:
            val += Fraction(int(frac), 10 ** len(frac))
        total += val * _UNITS[unit]
    result = (total + Fraction(1, 2)).__floor__()
    return -result if neg else result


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
