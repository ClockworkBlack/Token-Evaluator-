"""Answers for tasks B1-B3 and C1-C3."""

import math
import re
from fractions import Fraction


# ---------------------------------------------------------------- B1


def _is_num_ident(s):
    """True if s consists only of ASCII digits (and is non-empty)."""
    return len(s) > 0 and all("0" <= c <= "9" for c in s)


def _split_semver(v):
    """Return ((major, minor, patch), prerelease_or_None); build is dropped."""
    core = v
    plus = core.find("+")
    if plus != -1:
        core = core[:plus]
    hyphen = core.find("-")
    if hyphen != -1:
        pre = core[hyphen + 1:]
        core = core[:hyphen]
    else:
        pre = None
    major, minor, patch = (int(part) for part in core.split("."))
    return (major, minor, patch), pre


def compare_semver(a, b):
    """Compare two SemVer 2.0.0 versions; return -1, 0 or 1."""
    core_a, pre_a = _split_semver(a)
    core_b, pre_b = _split_semver(b)

    for x, y in zip(core_a, core_b):
        if x != y:
            return -1 if x < y else 1

    # Build metadata is ignored for precedence.
    if pre_a is None and pre_b is None:
        return 0
    if pre_a is None:
        return 1
    if pre_b is None:
        return -1

    ids_a = pre_a.split(".")
    ids_b = pre_b.split(".")
    for x, y in zip(ids_a, ids_b):
        x_num = _is_num_ident(x)
        y_num = _is_num_ident(y)
        if x_num and y_num:
            xi, yi = int(x), int(y)
            if xi != yi:
                return -1 if xi < yi else 1
        elif x_num != y_num:
            # Numeric identifiers always have lower precedence.
            return -1 if x_num else 1
        elif x != y:
            return -1 if x < y else 1

    if len(ids_a) == len(ids_b):
        return 0
    return -1 if len(ids_a) < len(ids_b) else 1


# ---------------------------------------------------------------- B2


_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_UNIT_ORDER = {"w": 0, "d": 1, "h": 2, "m": 3, "s": 4}
_PART_RE = re.compile(r"(0|[1-9][0-9]*)(?:\.([0-9]+))?([wdhms])")


def parse_duration(text):
    """Parse a duration string such as '1w2d', '-45m' or '1.5h' into seconds."""
    if not isinstance(text, str):
        raise ValueError("duration must be a string")

    rest = text
    negative = False
    if rest.startswith("-"):
        negative = True
        rest = rest[1:]
    if not rest:
        raise ValueError("empty duration: %r" % text)

    total = Fraction(0)
    pos = 0
    last_order = -1
    fraction_seen = False
    length = len(rest)

    while pos < length:
        if fraction_seen:
            # Only the final part may carry a fraction.
            raise ValueError("invalid duration: %r" % text)
        match = _PART_RE.match(rest, pos)
        if match is None:
            raise ValueError("invalid duration: %r" % text)
        whole, frac, unit = match.group(1), match.group(2), match.group(3)

        order = _UNIT_ORDER[unit]
        if order <= last_order:
            raise ValueError("units out of order or repeated: %r" % text)
        last_order = order

        value = Fraction(int(whole))
        if frac is not None:
            fraction_seen = True
            value += Fraction(int(frac), 10 ** len(frac))

        total += value * _UNIT_SECONDS[unit]
        pos = match.end()

    # Round the magnitude half away from zero, then apply the sign.
    seconds = math.floor(total + Fraction(1, 2))
    return -seconds if negative else seconds


# ---------------------------------------------------------------- B3


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    items = sorted(([s, e] for s, e in intervals), key=lambda iv: (iv[0], iv[1]))
    out = []
    for s, e in items:
        if out and s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


# ---------------------------------------------------------------- C1-C3

# C1: Simpson's paradox. B looks better overall (82.6% vs 78.0%) only because
#     B handled mostly city parcels. Within each area A is better
#     (city 93.1% vs 86.7%, rural 73.0% vs 68.8%), so at the 40/60 city/rural
#     mix A is predicted at ~81.0% against B's ~75.9%.
# C2: Total work is 32 h over 2 workers => >= 16, and the critical path
#     A->D->H is 15 h. A 16 h schedule exists:
#       W1: A 0-4, D 4-9, C 9-11, G 11-13, I 13-16
#       W2: B 0-3, E 3-7, F 7-10, H 10-16
# C3: FAILED entries in [13:55:00Z, 14:05:00Z): ana (13:56:10 and 14:00:30),
#     ben 13:57, dev 14:01, gus 13:55:00, ivy 13:58, jon 14:03, lee 13:59:30.
#     Excluded: cyd 13:54:59, max 13:54, kim 13:04, fay/nia at 14:05:00
#     (end exclusive), and the OK rows (eli, hal, cyd).
ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
