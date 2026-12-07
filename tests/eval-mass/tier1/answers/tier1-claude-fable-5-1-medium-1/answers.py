import re
from fractions import Fraction


def _split_semver(v):
    build_idx = v.find("+")
    if build_idx != -1:
        v = v[:build_idx]
    pre = None
    dash = v.find("-")
    if dash != -1:
        pre = v[dash + 1:].split(".")
        v = v[:dash]
    core = tuple(int(x) for x in v.split("."))
    return core, pre


def _cmp_ident(x, y):
    xn, yn = x.isdigit(), y.isdigit()
    if xn and yn:
        xi, yi = int(x), int(y)
        return (xi > yi) - (xi < yi)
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
    for x, y in zip(pa, pb):
        c = _cmp_ident(x, y)
        if c:
            return c
    return (len(pa) > len(pb)) - (len(pa) < len(pb))


_PART = re.compile(r"(0|[1-9][0-9]*)(\.[0-9]+)?([wdhms])")
_FULL = re.compile(r"(?:(?:0|[1-9][0-9]*)(?:\.[0-9]+)?[wdhms])+")
_UNITS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_ORDER = {"w": 0, "d": 1, "h": 2, "m": 3, "s": 4}


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("not a string")
    neg = False
    body = text
    if body.startswith("-"):
        neg = True
        body = body[1:]
    if not _FULL.fullmatch(body):
        raise ValueError("invalid duration: %r" % text)
    parts = list(_PART.finditer(body))
    total = Fraction(0)
    last_order = -1
    for i, m in enumerate(parts):
        whole, frac, unit = m.group(1), m.group(2), m.group(3)
        order = _ORDER[unit]
        if order <= last_order:
            raise ValueError("units out of order: %r" % text)
        last_order = order
        if frac is not None and i != len(parts) - 1:
            raise ValueError("fraction only allowed in last part: %r" % text)
        value = Fraction(whole + (frac or ""))
        total += value * _UNITS[unit]
    # total >= 0 here; round half away from zero == floor(total + 1/2)
    rounded = (total + Fraction(1, 2)).__floor__()
    return -rounded if neg else rounded


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    items = sorted([list(iv) for iv in intervals], key=lambda iv: (iv[0], iv[1]))
    out = [[items[0][0], items[0][1]]]
    for s, e in items[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
