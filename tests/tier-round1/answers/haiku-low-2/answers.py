import math
import re
from fractions import Fraction


def _ident_key(ident):
    # Numeric identifiers sort below alphanumeric ones; numeric ones compare as integers.
    if ident.isdigit():
        return (0, int(ident), "")
    return (1, 0, ident)


def compare_semver(a, b):
    def split(version):
        version = version.split("+", 1)[0]  # build metadata has no precedence
        core, _, pre = version.partition("-")
        core_nums = [int(x) for x in core.split(".")]
        pre_ids = pre.split(".") if pre else []
        return core_nums, pre_ids

    core_a, pre_a = split(a)
    core_b, pre_b = split(b)
    if core_a != core_b:
        return -1 if core_a < core_b else 1
    if pre_a == pre_b:
        return 0
    if not pre_a:  # a release outranks its pre-releases
        return 1
    if not pre_b:
        return -1
    for x, y in zip(pre_a, pre_b):
        if x != y:
            return -1 if _ident_key(x) < _ident_key(y) else 1
    # All shared identifiers equal: the longer set has higher precedence.
    return -1 if len(pre_a) < len(pre_b) else 1


_PART = re.compile(r"(0|[1-9][0-9]*)(?:\.([0-9]+))?([wdhms])")
_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_ORDER = "wdhms"


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("duration must be a string")
    negative = text.startswith("-")
    body = text[1:] if negative else text
    if not body:
        raise ValueError("empty duration")

    matches = []
    pos = 0
    while pos < len(body):
        m = _PART.match(body, pos)
        if m is None:
            raise ValueError("invalid duration: %r" % text)
        matches.append(m)
        pos = m.end()

    total = Fraction(0)
    last_index = -1
    for i, m in enumerate(matches):
        integer, fraction, unit = m.group(1), m.group(2), m.group(3)
        if fraction is not None and i != len(matches) - 1:
            raise ValueError("only the last part may have a fraction")
        index = _ORDER.index(unit)
        if index <= last_index:
            raise ValueError("units must be strictly descending and unique")
        last_index = index
        value = Fraction(int(integer))
        if fraction is not None:
            value += Fraction(int(fraction), 10 ** len(fraction))
        total += value * _SECONDS[unit]

    rounded = math.floor(total + Fraction(1, 2))  # halves away from zero for non-negative totals
    return -rounded if negative else rounded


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
