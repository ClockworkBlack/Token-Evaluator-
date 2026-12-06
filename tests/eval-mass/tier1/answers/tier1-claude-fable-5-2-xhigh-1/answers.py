import re
from fractions import Fraction


# ---------------------------------------------------------------------------
# B1. compare_semver
# ---------------------------------------------------------------------------

_ASCII_DIGITS = "0123456789"


def _is_numeric(identifier):
    return identifier != "" and all(c in _ASCII_DIGITS for c in identifier)


def _cmp_numeric_str(x, y):
    """Compare two non-negative decimal digit strings numerically."""
    x = x.lstrip("0")
    y = y.lstrip("0")
    if len(x) != len(y):
        return -1 if len(x) < len(y) else 1
    if x == y:
        return 0
    return -1 if x < y else 1


def _split_semver(version):
    # Build metadata is ignored for precedence. Strip it first, because it
    # may itself contain hyphens.
    version = version.split("+", 1)[0]
    if "-" in version:
        core, pre = version.split("-", 1)
        pre_ids = pre.split(".")
    else:
        core, pre_ids = version, None
    return core.split("."), pre_ids


def compare_semver(a, b):
    core_a, pre_a = _split_semver(a)
    core_b, pre_b = _split_semver(b)

    # major.minor.patch, compared numerically
    for x, y in zip(core_a, core_b):
        c = _cmp_numeric_str(x, y)
        if c:
            return c
    if len(core_a) != len(core_b):
        return -1 if len(core_a) < len(core_b) else 1

    # A version without a pre-release outranks one with a pre-release.
    if pre_a is None and pre_b is None:
        return 0
    if pre_a is None:
        return 1
    if pre_b is None:
        return -1

    for x, y in zip(pre_a, pre_b):
        if x == y:
            continue
        x_num = _is_numeric(x)
        y_num = _is_numeric(y)
        if x_num and y_num:
            c = _cmp_numeric_str(x, y)
            if c:
                return c
            continue
        if x_num:
            return -1  # numeric identifiers rank below alphanumeric ones
        if y_num:
            return 1
        return -1 if x < y else 1  # ASCII order

    if len(pre_a) == len(pre_b):
        return 0
    return -1 if len(pre_a) < len(pre_b) else 1


# ---------------------------------------------------------------------------
# B2. parse_duration
# ---------------------------------------------------------------------------

_DURATION_PART = re.compile(r"(0|[1-9][0-9]*)(?:\.([0-9]+))?([wdhms])")
_UNIT_ORDER = "wdhms"
_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("duration must be a string")

    pos = 0
    end = len(text)
    negative = False
    if text.startswith("-"):
        negative = True
        pos = 1
    if pos >= end:
        raise ValueError("duration has no parts: %r" % (text,))

    total = Fraction(0)
    last_rank = -1
    seen_fraction = False

    while pos < end:
        if seen_fraction:
            raise ValueError("only the last part may have a fraction: %r" % (text,))
        m = _DURATION_PART.match(text, pos)
        if m is None:
            raise ValueError("invalid duration: %r" % (text,))
        whole, frac, unit = m.groups()

        rank = _UNIT_ORDER.index(unit)
        if rank <= last_rank:
            raise ValueError("units out of order or repeated: %r" % (text,))
        last_rank = rank

        value = Fraction(int(whole))
        if frac is not None:
            seen_fraction = True
            value += Fraction(int(frac), 10 ** len(frac))

        total += value * _UNIT_SECONDS[unit]
        pos = m.end()

    # total >= 0 here: round half up, which is half away from zero once the
    # sign is applied afterwards.
    seconds = (2 * total.numerator + total.denominator) // (2 * total.denominator)
    return -seconds if negative else seconds


# ---------------------------------------------------------------------------
# B3. merge_intervals
# ---------------------------------------------------------------------------

def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    out = []
    for s, e in sorted(intervals, key=lambda iv: (iv[0], iv[1])):
        if out and s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


# ---------------------------------------------------------------------------
# C1-C3
# ---------------------------------------------------------------------------
# c1: A is better within each area (city 93.1% vs 86.7%, rural 73.0% vs
#     68.8%); at 60% rural A expects about 81% on time vs about 76% for B.
# c2: 32 hours of work on two workers gives a lower bound of 16, achieved by
#     W1: A(0-4) D(4-9) C(9-11) G(11-13) I(13-16)
#     W2: B(0-3) E(3-7) F(7-10) H(10-16)
# c3: FAILED in [13:55:00, 14:05:00) UTC: ana, ben, dev, gus, ivy, jon, lee.

ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
