import math
import re
from fractions import Fraction


# ---------------------------------------------------------------- B1

def _cmp(x, y):
    return (x > y) - (x < y)


def _split_semver(version):
    """Return ((major, minor, patch), pre-release identifiers or None)."""
    version = version.split("+", 1)[0]  # build metadata never affects precedence
    core, sep, pre = version.partition("-")
    major, minor, patch = (int(part) for part in core.split("."))
    return (major, minor, patch), (pre.split(".") if sep else None)


def _is_numeric(identifier):
    return identifier != "" and all("0" <= ch <= "9" for ch in identifier)


def compare_semver(a, b):
    core_a, pre_a = _split_semver(a)
    core_b, pre_b = _split_semver(b)
    if core_a != core_b:
        return _cmp(core_a, core_b)
    if pre_a is None or pre_b is None:
        # A normal version outranks a pre-release of the same core version.
        return _cmp(pre_a is None, pre_b is None)
    for x, y in zip(pre_a, pre_b):
        x_num, y_num = _is_numeric(x), _is_numeric(y)
        if x_num and y_num:
            result = _cmp(int(x), int(y))
        elif x_num or y_num:
            result = -1 if x_num else 1  # numeric identifiers rank lower
        else:
            result = _cmp(x, y)  # ASCII sort order
        if result:
            return result
    # All shared identifiers equal: the longer pre-release ranks higher.
    return _cmp(len(pre_a), len(pre_b))


# ---------------------------------------------------------------- B2

_NUM = r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?"
_DURATION_RE = re.compile(
    r"(-)?" + "".join(r"(?:(" + _NUM + r")" + unit + r")?" for unit in "wdhms")
)
_UNIT_SECONDS = (604800, 86400, 3600, 60, 1)


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("duration must be a string")
    match = _DURATION_RE.fullmatch(text)
    if match is None:
        raise ValueError("invalid duration: %r" % (text,))
    parts = [
        (num, secs)
        for num, secs in zip(match.groups()[1:], _UNIT_SECONDS)
        if num is not None
    ]
    if not parts:
        raise ValueError("invalid duration: %r" % (text,))
    if any("." in num for num, _ in parts[:-1]):
        raise ValueError("only the last part may have a fraction: %r" % (text,))
    total = sum((Fraction(num) * secs for num, secs in parts), Fraction(0))
    # total >= 0 here, so rounding halves up is rounding them away from zero.
    seconds = math.floor(total + Fraction(1, 2))
    return -seconds if match.group(1) else seconds


# ---------------------------------------------------------------- B3

def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    out = []
    for s, e in sorted(intervals, key=lambda iv: iv[0]):
        if out and s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


# ---------------------------------------------------------------- C

ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
