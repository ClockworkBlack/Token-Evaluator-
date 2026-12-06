import re
from fractions import Fraction


def compare_semver(a, b):
    def parse(v):
        v = v.strip().split("+", 1)[0]
        if "-" in v:
            core, pre = v.split("-", 1)
            pre = pre.split(".")
        else:
            core, pre = v, None
        nums = [int(x) for x in core.split(".")]
        return nums, pre

    def cmp(x, y):
        return (x > y) - (x < y)

    na, pa = parse(a)
    nb, pb = parse(b)
    c = cmp(na, nb)
    if c:
        return c
    if pa is None and pb is None:
        return 0
    if pa is None:
        return 1
    if pb is None:
        return -1
    for x, y in zip(pa, pb):
        xn = x.isdigit()
        yn = y.isdigit()
        if xn and yn:
            c = cmp(int(x), int(y))
        elif xn:
            c = -1
        elif yn:
            c = 1
        else:
            c = cmp(x, y)
        if c:
            return c
    return cmp(len(pa), len(pb))


_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_UNIT_ORDER = "wdhms"
_DURATION_RE = re.compile(r"-?(?:[0-9]+(?:\.[0-9]+)?[wdhms])+")
_PART_RE = re.compile(r"([0-9]+)(?:\.([0-9]+))?([wdhms])")


def parse_duration(text):
    if not isinstance(text, str) or not _DURATION_RE.fullmatch(text):
        raise ValueError("invalid duration: %r" % (text,))
    negative = text.startswith("-")
    body = text[1:] if negative else text
    parts = _PART_RE.findall(body)
    total = Fraction(0)
    last_index = -1
    for i, (whole, frac, unit) in enumerate(parts):
        if len(whole) > 1 and whole[0] == "0":
            raise ValueError("leading zeros: %r" % (text,))
        if frac and i != len(parts) - 1:
            raise ValueError("fraction only allowed on last part: %r" % (text,))
        index = _UNIT_ORDER.index(unit)
        if index <= last_index:
            raise ValueError("units out of order: %r" % (text,))
        last_index = index
        value = Fraction(int(whole))
        if frac:
            value += Fraction(int(frac), 10 ** len(frac))
        total += value * _UNIT_SECONDS[unit]
    # round half away from zero (total is a non-negative magnitude here)
    seconds = (total + Fraction(1, 2)).__floor__()
    return -seconds if negative else seconds


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    out = []
    for s, e in sorted((iv[0], iv[1]) for iv in intervals):
        if out and s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
