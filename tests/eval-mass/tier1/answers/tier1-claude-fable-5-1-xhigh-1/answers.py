import math
import re
from fractions import Fraction


# ---------------------------------------------------------------------------
# B1. Semantic Versioning 2.0.0 precedence
# ---------------------------------------------------------------------------

def _is_numeric_ident(ident):
    return ident != "" and all(ch in "0123456789" for ch in ident)


def _cmp(x, y):
    return (x > y) - (x < y)


def _parse_semver(version):
    # Build metadata (after '+') never affects precedence.
    version = version.split("+", 1)[0]
    if "-" in version:
        core, pre = version.split("-", 1)
        pre_ids = pre.split(".")
    else:
        core, pre_ids = version, []
    major, minor, patch = (int(x) for x in core.split("."))
    return (major, minor, patch), pre_ids


def compare_semver(a, b):
    core_a, pre_a = _parse_semver(a)
    core_b, pre_b = _parse_semver(b)

    c = _cmp(core_a, core_b)
    if c:
        return c

    # A pre-release version has lower precedence than the normal version.
    if not pre_a and not pre_b:
        return 0
    if not pre_a:
        return 1
    if not pre_b:
        return -1

    for x, y in zip(pre_a, pre_b):
        x_num, y_num = _is_numeric_ident(x), _is_numeric_ident(y)
        if x_num and y_num:
            c = _cmp(int(x), int(y))
        elif x_num:
            c = -1          # numeric identifiers rank below alphanumeric ones
        elif y_num:
            c = 1
        else:
            c = _cmp(x, y)  # ASCII lexical order
        if c:
            return c

    # All shared identifiers equal: the longer pre-release ranks higher.
    return _cmp(len(pre_a), len(pre_b))


# ---------------------------------------------------------------------------
# B2. Duration parsing
# ---------------------------------------------------------------------------

_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_UNIT_ORDER = "wdhms"
_PART_RE = re.compile(r"(0|[1-9][0-9]*)(\.[0-9]+)?([wdhms])")


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("duration must be a string")

    body = text
    negative = False
    if body.startswith("-"):
        negative = True
        body = body[1:]
    if not body:
        raise ValueError("duration has no parts: %r" % (text,))

    # Tokenise strictly: every character must belong to a valid part.
    parts = []
    pos = 0
    while pos < len(body):
        m = _PART_RE.match(body, pos)
        if m is None:
            raise ValueError("invalid duration: %r" % (text,))
        parts.append(m.groups())
        pos = m.end()

    total = Fraction(0)
    last_index = -1
    for i, (int_part, frac_part, unit) in enumerate(parts):
        idx = _UNIT_ORDER.index(unit)
        if idx <= last_index:
            raise ValueError("units out of order or repeated: %r" % (text,))
        last_index = idx
        if frac_part is not None and i != len(parts) - 1:
            raise ValueError("only the last part may have a fraction: %r" % (text,))
        value = Fraction(int_part + (frac_part or ""))
        total += value * _UNIT_SECONDS[unit]

    # total is non-negative here; round half up, then apply the sign, which
    # yields "halves away from zero" overall.
    rounded = math.floor(total + Fraction(1, 2))
    return -rounded if negative else rounded


# ---------------------------------------------------------------------------
# B3. Interval merging (corrected)
# ---------------------------------------------------------------------------

def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    ordered = sorted([s, e] for s, e in intervals)  # fresh copies, input untouched
    out = [ordered[0]]
    for s, e in ordered[1:]:
        last = out[-1]
        if s <= last[1]:            # overlap or shared endpoint
            if e > last[1]:
                last[1] = e         # extend only if this interval reaches further
        else:
            out.append([s, e])
    return out


# ---------------------------------------------------------------------------
# C. Analysis answers
# ---------------------------------------------------------------------------
# C1: A is better in both city (93.1% vs 86.7%) and rural (73.0% vs 68.8%);
#     B's overall lead is Simpson's paradox from its city-heavy mix. With 60%
#     rural, A ~81.0% vs B ~75.9%.
# C2: Total work 32h over 2 workers gives a lower bound of 16h, achieved by
#     W1: B(0-3) F(3-6) E(6-10) H(10-16); W2: A(0-4) D(4-9) C(9-11) G(11-13) I(13-16).
# C3: FAILED logins in [13:55:00Z, 14:05:00Z): ana, ben, dev, gus, ivy, jon, lee.
ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
