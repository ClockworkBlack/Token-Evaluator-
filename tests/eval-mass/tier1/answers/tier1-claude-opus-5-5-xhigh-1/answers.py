import math
import re
from fractions import Fraction


# ---------------------------------------------------------------- B1

def _is_numeric_id(s):
    return s != "" and all("0" <= c <= "9" for c in s)


def _cmp(x, y):
    return (x > y) - (x < y)


def _parse_semver(v):
    v = v.split("+", 1)[0]          # build metadata is ignored for precedence
    if "-" in v:
        core, pre = v.split("-", 1)
        pre_ids = pre.split(".")
    else:
        core, pre_ids = v, None
    major, minor, patch = (int(x) for x in core.split("."))
    return (major, minor, patch), pre_ids


def _cmp_identifier(x, y):
    xn, yn = _is_numeric_id(x), _is_numeric_id(y)
    if xn and yn:
        return _cmp(int(x), int(y))
    if xn:
        return -1                   # numeric identifiers have lower precedence
    if yn:
        return 1
    return _cmp(x, y)               # ASCII lexical comparison


def compare_semver(a, b):
    core_a, pre_a = _parse_semver(a)
    core_b, pre_b = _parse_semver(b)
    c = _cmp(core_a, core_b)
    if c:
        return c
    if pre_a is None and pre_b is None:
        return 0
    if pre_a is None:
        return 1                    # release > pre-release
    if pre_b is None:
        return -1
    for x, y in zip(pre_a, pre_b):
        c = _cmp_identifier(x, y)
        if c:
            return c
    return _cmp(len(pre_a), len(pre_b))


# ---------------------------------------------------------------- B2

_PART_RE = re.compile(r"(0|[1-9][0-9]*)(?:\.([0-9]+))?([wdhms])")
_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_UNIT_ORDER = "wdhms"


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("duration must be a string")
    pos = 0
    negative = False
    if text.startswith("-"):
        negative = True
        pos = 1
    if pos >= len(text):
        raise ValueError("invalid duration: %r" % (text,))

    total = Fraction(0)
    last_rank = -1
    while pos < len(text):
        m = _PART_RE.match(text, pos)
        if m is None:
            raise ValueError("invalid duration: %r" % (text,))
        int_part, frac_part, unit = m.groups()
        rank = _UNIT_ORDER.index(unit)
        if rank <= last_rank:
            raise ValueError("units out of order or repeated: %r" % (text,))
        last_rank = rank
        value = Fraction(int(int_part))
        if frac_part is not None:
            if m.end() != len(text):
                raise ValueError("only the last part may have a fraction: %r" % (text,))
            value += Fraction(int(frac_part), 10 ** len(frac_part))
        total += value * _UNIT_SECONDS[unit]
        pos = m.end()

    # total >= 0 here; round half away from zero, then apply sign
    seconds = math.floor(total + Fraction(1, 2))
    return -seconds if negative else seconds


# ---------------------------------------------------------------- B3

def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    items = sorted(([iv[0], iv[1]] for iv in intervals), key=lambda iv: (iv[0], iv[1]))
    out = []
    for s, e in items:
        if out and s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


# ---------------------------------------------------------------- C

ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
