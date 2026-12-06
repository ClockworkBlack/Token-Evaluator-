import re
from fractions import Fraction


# ---------------------------------------------------------------- B1
def compare_semver(a, b):
    def split(v):
        v = v.split("+", 1)[0]  # build metadata is ignored for precedence
        if "-" in v:
            core, pre = v.split("-", 1)
            pre_ids = pre.split(".")
        else:
            core, pre_ids = v, None
        nums = tuple(int(x) for x in core.split("."))
        return nums, pre_ids

    def cmp(x, y):
        return (x > y) - (x < y)

    na, pa = split(a)
    nb, pb = split(b)
    c = cmp(na, nb)
    if c:
        return c
    if pa is None and pb is None:
        return 0
    if pa is None:
        return 1
    if pb is None:
        return -1
    for x, y in zip(pa, pb):
        xn, yn = x.isdigit(), y.isdigit()
        if xn and yn:
            c = cmp(int(x), int(y))
        elif xn:
            c = -1
        elif yn:
            c = 1
        else:
            c = cmp(x, y)
        if c:
            return c
    return cmp(len(pa), len(pb))


# ---------------------------------------------------------------- B2
_PART = re.compile(r"(0|[1-9][0-9]*)(?:\.([0-9]+))?([wdhms])")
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
        raise ValueError("empty duration")

    total = Fraction(0)
    last_rank = -1
    while pos < len(text):
        m = _PART.match(text, pos)
        if not m:
            raise ValueError("invalid duration: %r" % text)
        int_part, frac_part, unit = m.group(1), m.group(2), m.group(3)
        rank = _UNIT_ORDER.index(unit)
        if rank <= last_rank:
            raise ValueError("units out of order or repeated: %r" % text)
        last_rank = rank
        pos = m.end()
        if frac_part is not None and pos != len(text):
            raise ValueError("only the last part may have a fraction: %r" % text)
        value = Fraction(int(int_part))
        if frac_part is not None:
            value += Fraction(int(frac_part), 10 ** len(frac_part))
        total += value * _UNIT_SECONDS[unit]

    # round half away from zero (total is non-negative here)
    rounded = int(total + Fraction(1, 2))  # floor for non-negative values
    return -rounded if negative else rounded


# ---------------------------------------------------------------- B3
def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    out = []
    for s, e in sorted(([iv[0], iv[1]] for iv in intervals), key=lambda iv: iv[0]):
        if out and s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


# ---------------------------------------------------------------- C
ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
