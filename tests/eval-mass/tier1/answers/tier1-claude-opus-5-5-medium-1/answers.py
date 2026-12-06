import re
from fractions import Fraction


def compare_semver(a, b):
    def parse(v):
        v = v.split("+", 1)[0]
        if "-" in v:
            core, pre = v.split("-", 1)
            pre_ids = pre.split(".")
        else:
            core, pre_ids = v, None
        major, minor, patch = (int(x) for x in core.split("."))
        return (major, minor, patch), pre_ids

    def cmp(x, y):
        return (x > y) - (x < y)

    core_a, pre_a = parse(a)
    core_b, pre_b = parse(b)

    c = cmp(core_a, core_b)
    if c:
        return c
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
            c = -1
        elif y_num:
            c = 1
        else:
            c = cmp(x, y)
        if c:
            return c
    return cmp(len(pre_a), len(pre_b))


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
        raise ValueError("empty duration")

    total = Fraction(0)
    last_rank = -1
    seen_fraction = False
    while pos < len(text):
        if seen_fraction:
            raise ValueError("only the last part may have a fraction")
        m = _PART_RE.match(text, pos)
        if not m:
            raise ValueError("invalid duration: %r" % text)
        int_part, frac_part, unit = m.group(1), m.group(2), m.group(3)
        rank = _UNIT_ORDER.index(unit)
        if rank <= last_rank:
            raise ValueError("units out of order or repeated")
        last_rank = rank
        value = Fraction(int(int_part))
        if frac_part is not None:
            seen_fraction = True
            value += Fraction(int(frac_part), 10 ** len(frac_part))
        total += value * _UNIT_SECONDS[unit]
        pos = m.end()

    # round half away from zero (total is non-negative here)
    n = int(total + Fraction(1, 2))  # floor for non-negative values
    return -n if negative else n


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    items = sorted((list(iv) for iv in intervals), key=lambda iv: (iv[0], iv[1]))
    out = []
    for s, e in items:
        if out and s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
