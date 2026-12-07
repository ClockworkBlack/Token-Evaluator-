import re
from fractions import Fraction


def compare_semver(a, b):
    def parse(v):
        v = v.split("+", 1)[0]  # build metadata is ignored for precedence
        if "-" in v:
            core, pre = v.split("-", 1)
            pre_ids = pre.split(".")
        else:
            core, pre_ids = v, None
        nums = [int(x) for x in core.split(".")]
        return nums, pre_ids

    a_core, a_pre = parse(a)
    b_core, b_pre = parse(b)

    if a_core != b_core:
        return -1 if a_core < b_core else 1

    if a_pre is None and b_pre is None:
        return 0
    if a_pre is None:
        return 1   # release > pre-release
    if b_pre is None:
        return -1

    for x, y in zip(a_pre, b_pre):
        if x == y:
            continue
        x_num, y_num = x.isdigit(), y.isdigit()
        if x_num and y_num:
            return -1 if int(x) < int(y) else 1
        if x_num:
            return -1  # numeric identifiers have lower precedence
        if y_num:
            return 1
        return -1 if x < y else 1

    if len(a_pre) == len(b_pre):
        return 0
    return -1 if len(a_pre) < len(b_pre) else 1


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("duration must be a string")
    s = text
    negative = s.startswith("-")
    if negative:
        s = s[1:]

    token = r"(?:0|[1-9]\d*)(?:\.\d+)?[wdhms]"
    if not re.fullmatch("(?:%s)+" % token, s):
        raise ValueError("invalid duration: %r" % text)

    parts = re.findall(r"((?:0|[1-9]\d*)(?:\.\d+)?)([wdhms])", s)

    order = "wdhms"
    seconds = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}

    last_index = -1
    total = Fraction(0)
    for i, (num, unit) in enumerate(parts):
        idx = order.index(unit)
        if idx <= last_index:
            raise ValueError("units out of order or repeated: %r" % text)
        last_index = idx
        if "." in num and i != len(parts) - 1:
            raise ValueError("only the last part may be fractional: %r" % text)
        total += Fraction(num) * seconds[unit]

    # round half away from zero (total is nonnegative here)
    rounded = int(total + Fraction(1, 2))
    return -rounded if negative else rounded


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    ivs = sorted([s, e] for s, e in intervals)
    out = []
    for s, e in ivs:
        if out and s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
