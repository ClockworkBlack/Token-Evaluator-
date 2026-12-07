"""Solutions for tasks B1, B2, B3 and answers for C1, C2, C3."""

import re
from fractions import Fraction

# ---------------------------------------------------------------------------
# B1. SemVer 2.0.0 precedence
# ---------------------------------------------------------------------------

_DIGITS = frozenset("0123456789")


def _sign(x):
    return -1 if x < 0 else (1 if x > 0 else 0)


def _is_numeric_identifier(s):
    return len(s) > 0 and all(c in _DIGITS for c in s)


def _split_semver(v):
    """Return ((major, minor, patch), pre_release_or_None); build is dropped."""
    core = v.split("+", 1)[0]          # build metadata is ignored entirely
    if "-" in core:                     # first '-' starts the pre-release
        core, pre = core.split("-", 1)
    else:
        pre = None
    major, minor, patch = (int(p) for p in core.split("."))
    return (major, minor, patch), pre


def compare_semver(a, b):
    """Compare SemVer 2.0.0 strings, returning -1, 0 or 1."""
    core_a, pre_a = _split_semver(a)
    core_b, pre_b = _split_semver(b)

    if core_a != core_b:
        return -1 if core_a < core_b else 1

    # Build metadata does not affect precedence; identical pre-release parts tie.
    if pre_a == pre_b:
        return 0
    # A version without pre-release has higher precedence.
    if pre_a is None:
        return 1
    if pre_b is None:
        return -1

    ids_a = pre_a.split(".")
    ids_b = pre_b.split(".")
    for x, y in zip(ids_a, ids_b):
        num_x = _is_numeric_identifier(x)
        num_y = _is_numeric_identifier(y)
        if num_x and num_y:
            ix, iy = int(x), int(y)
            if ix != iy:
                return _sign(ix - iy)
        elif num_x != num_y:
            # Numeric identifiers always have lower precedence than alphanumeric.
            return -1 if num_x else 1
        elif x != y:
            return -1 if x < y else 1
    # All preceding identifiers equal: the shorter set has lower precedence.
    return _sign(len(ids_a) - len(ids_b))


# ---------------------------------------------------------------------------
# B2. Duration parsing
# ---------------------------------------------------------------------------

_PART_RE = re.compile(r"(0|[1-9][0-9]*)(?:\.([0-9]+))?([wdhms])")
_UNIT_ORDER = {"w": 0, "d": 1, "h": 2, "m": 3, "s": 4}
_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_duration(text):
    """Convert a duration string such as "1w2d3h4m5s" or "-1.5h" to whole seconds."""
    if not isinstance(text, str):
        raise ValueError("duration must be a string")

    body = text
    negative = body.startswith("-")
    if negative:
        body = body[1:]
    if not body:
        raise ValueError("invalid duration: %r" % (text,))

    total = Fraction(0)
    pos = 0
    last_order = -1
    fraction_seen = False
    length = len(body)

    while pos < length:
        if fraction_seen:
            # Only the final part may carry a fraction.
            raise ValueError("invalid duration: %r" % (text,))
        m = _PART_RE.match(body, pos)
        if m is None:
            raise ValueError("invalid duration: %r" % (text,))

        whole, frac, unit = m.group(1), m.group(2), m.group(3)

        order = _UNIT_ORDER[unit]
        if order <= last_order:
            raise ValueError("invalid duration: %r" % (text,))
        last_order = order

        if frac is None:
            value = Fraction(int(whole))
        else:
            fraction_seen = True
            value = Fraction(int(whole + frac), 10 ** len(frac))

        total += value * _UNIT_SECONDS[unit]
        pos = m.end()

    # Round half away from zero (total is non-negative here; sign applied after).
    num, den = total.numerator, total.denominator
    seconds = (2 * num + den) // (2 * den)
    return -seconds if negative else seconds


# ---------------------------------------------------------------------------
# B3. Interval merging (corrected)
# ---------------------------------------------------------------------------

def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    items = sorted(([iv[0], iv[1]] for iv in intervals),
                   key=lambda iv: (iv[0], iv[1]))
    out = []
    for start, end in items:
        if out and start <= out[-1][1]:
            if end > out[-1][1]:
                out[-1][1] = end
        else:
            out.append([start, end])
    return out


# ---------------------------------------------------------------------------
# C answers
# ---------------------------------------------------------------------------
# C1: Simpson's paradox. A wins in both strata (city 93.1% vs 86.7%, rural
#     73.0% vs 68.8%); B only looks better overall because its mix is mostly
#     city parcels. At next year's 60% rural mix: A ~81.0%, B ~75.9% -> A.
# C2: Total work 32h over 2 workers -> lower bound 16h; critical path
#     A->D->H is 15h. A 16h schedule exists:
#     W1: B 0-3, E 3-7, F 7-10, H 10-16
#     W2: A 0-4, D 4-9, C 9-11, G 11-13, I 13-16
# C3: FAILED logins in [13:55:00Z, 14:05:00Z): ana (13:56:10Z, 14:00:30Z),
#     ben 13:57Z, dev 14:01Z, gus 13:55:00Z, ivy 13:58Z, jon 14:03Z,
#     lee 13:59:30Z -> 7 distinct users. (cyd 13:54:59Z, max 13:54Z and
#     kim 13:04Z are too early; fay and nia land exactly at 14:05:00Z.)
ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
