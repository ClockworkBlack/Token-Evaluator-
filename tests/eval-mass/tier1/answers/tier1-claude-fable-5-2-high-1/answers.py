import re
from fractions import Fraction


# ---------------------------------------------------------------------------
# B1
# ---------------------------------------------------------------------------
def compare_semver(a, b):
    """Return -1, 0 or 1 according to SemVer 2.0.0 precedence."""

    def parse(v):
        v = v.strip().split("+", 1)[0]          # build metadata is ignored
        if "-" in v:
            core, pre = v.split("-", 1)
            pre = pre.split(".")
        else:
            core, pre = v, None
        nums = tuple(int(x) for x in core.split("."))
        return nums, pre

    def cmp(x, y):
        return (x > y) - (x < y)

    core_a, pre_a = parse(a)
    core_b, pre_b = parse(b)

    c = cmp(core_a, core_b)
    if c:
        return c

    # A version without a pre-release has higher precedence than one with.
    if pre_a is None and pre_b is None:
        return 0
    if pre_a is None:
        return 1
    if pre_b is None:
        return -1

    for x, y in zip(pre_a, pre_b):
        x_num = x.isdigit()
        y_num = y.isdigit()
        if x_num and y_num:
            c = cmp(int(x), int(y))
        elif x_num:
            c = -1                               # numeric < alphanumeric
        elif y_num:
            c = 1
        else:
            c = cmp(x, y)                        # ASCII order
        if c:
            return c

    return cmp(len(pre_a), len(pre_b))


# ---------------------------------------------------------------------------
# B2
# ---------------------------------------------------------------------------
_DUR_FULL_RE = re.compile(r"-?(?:(?:0|[1-9][0-9]*)(?:\.[0-9]+)?[wdhms])+")
_DUR_PART_RE = re.compile(r"(0|[1-9][0-9]*)(?:\.([0-9]+))?([wdhms])")
_UNIT_ORDER = "wdhms"
_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_duration(text):
    """Convert a duration string such as '1w2d3h4m5.5s' to whole seconds."""
    if not isinstance(text, str):
        raise ValueError("duration must be a string")
    if not _DUR_FULL_RE.fullmatch(text):
        raise ValueError("invalid duration: %r" % (text,))

    negative = text.startswith("-")
    body = text[1:] if negative else text
    parts = _DUR_PART_RE.findall(body)
    if not parts:
        raise ValueError("invalid duration: %r" % (text,))

    total = Fraction(0)
    last_rank = -1
    last_index = len(parts) - 1
    for i, (whole, frac, unit) in enumerate(parts):
        rank = _UNIT_ORDER.index(unit)
        if rank <= last_rank:
            raise ValueError("units out of order or repeated: %r" % (text,))
        last_rank = rank
        if frac and i != last_index:
            raise ValueError("only the last part may have a fraction: %r" % (text,))
        value = Fraction(int(whole))
        if frac:
            value += Fraction(int(frac), 10 ** len(frac))
        total += value * _UNIT_SECONDS[unit]

    # Round the magnitude half up, then apply the sign (half away from zero).
    seconds = (2 * total.numerator + total.denominator) // (2 * total.denominator)
    return -seconds if negative and seconds else seconds


# ---------------------------------------------------------------------------
# B3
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
# c1: A is better in both areas (city 93.1% vs 86.7%, rural 73.0% vs 68.8%);
#     at 60% rural A is about 81% on time vs about 76% for B.
# c2: lower bound is 32 work hours / 2 workers = 16, and it is achievable:
#     W1: A 0-4, D 4-9, C 9-11, G 11-13, I 13-16
#     W2: B 0-3, E 3-7, F 7-10, H 10-16
# c3: FAILED in [13:55:00Z, 14:05:00Z): ana, ben, dev, gus, ivy, jon, lee.
ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
