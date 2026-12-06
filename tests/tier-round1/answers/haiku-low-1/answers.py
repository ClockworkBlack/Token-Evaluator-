import math
import re
from fractions import Fraction


def _parse_semver(v):
    core_pre = v.split("+", 1)[0]
    if "-" in core_pre:
        core, pre = core_pre.split("-", 1)
        pre_ids = pre.split(".")
    else:
        core, pre_ids = core_pre, None
    major, minor, patch = (int(x) for x in core.split("."))
    return (major, minor, patch), pre_ids


def _cmp(x, y):
    return (x > y) - (x < y)


def _cmp_pre(p, q):
    for x, y in zip(p, q):
        xn, yn = x.isdigit(), y.isdigit()
        if xn and yn:
            c = _cmp(int(x), int(y))
        elif xn:
            return -1
        elif yn:
            return 1
        else:
            c = _cmp(x, y)
        if c:
            return c
    return _cmp(len(p), len(q))


def compare_semver(a, b):
    core_a, pre_a = _parse_semver(a)
    core_b, pre_b = _parse_semver(b)
    c = _cmp(core_a, core_b)
    if c:
        return c
    if pre_a is None and pre_b is None:
        return 0
    if pre_a is None:
        return 1
    if pre_b is None:
        return -1
    return _cmp_pre(pre_a, pre_b)


_PART = re.compile(r"(0|[1-9][0-9]*)(\.[0-9]+)?([wdhms])")
_RANK = {"w": 0, "d": 1, "h": 2, "m": 3, "s": 4}
_SECS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("duration must be a string")
    neg = text.startswith("-")
    body = text[1:] if neg else text
    if not body:
        raise ValueError("empty duration")
    pos = 0
    last_rank = -1
    total = Fraction(0)
    while pos < len(body):
        m = _PART.match(body, pos)
        if m is None:
            raise ValueError("invalid duration: %r" % text)
        num, frac, unit = m.group(1), m.group(2), m.group(3)
        if frac is not None and m.end() != len(body):
            raise ValueError("only the last part may have a fraction")
        rank = _RANK[unit]
        if rank <= last_rank:
            raise ValueError("units must be strictly descending")
        last_rank = rank
        total += Fraction(num + (frac or "")) * _SECS[unit]
        pos = m.end()
    rounded = math.floor(total + Fraction(1, 2))
    return -rounded if neg else rounded


def merge_intervals(intervals):
    out = []
    for s, e in sorted(intervals):
        if out and s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
