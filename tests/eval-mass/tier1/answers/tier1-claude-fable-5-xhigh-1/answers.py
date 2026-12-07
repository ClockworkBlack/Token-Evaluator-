from fractions import Fraction
import re


def compare_semver(a, b):
    """Compare two SemVer 2.0.0 strings; return -1, 0, or 1."""

    def parse(v):
        v = v.split("+", 1)[0]  # build metadata is ignored for precedence
        if "-" in v:
            core, pre = v.split("-", 1)
            pre_ids = pre.split(".")
        else:
            core, pre_ids = v, None
        nums = tuple(int(x) for x in core.split("."))
        return nums, pre_ids

    core_a, pre_a = parse(a)
    core_b, pre_b = parse(b)

    if core_a != core_b:
        return -1 if core_a < core_b else 1

    if pre_a is None and pre_b is None:
        return 0
    if pre_a is None:  # a release outranks any pre-release
        return 1
    if pre_b is None:
        return -1

    for x, y in zip(pre_a, pre_b):
        if x == y:
            continue
        x_num, y_num = x.isdigit(), y.isdigit()
        if x_num and y_num:
            return -1 if int(x) < int(y) else 1
        if x_num:  # numeric identifiers have lower precedence
            return -1
        if y_num:
            return 1
        return -1 if x < y else 1

    if len(pre_a) == len(pre_b):
        return 0
    return -1 if len(pre_a) < len(pre_b) else 1


def parse_duration(text):
    """Convert a duration string like '-1d2.5h' to whole seconds."""
    s = text
    negative = s.startswith("-")
    if negative:
        s = s[1:]

    token = r"\d+(?:\.\d+)?[wdhms]"
    if not re.fullmatch("(?:%s)+" % token, s):
        raise ValueError(text)

    parts = re.findall(r"(\d+(?:\.\d+)?)([wdhms])", s)
    seconds_per = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
    order = "wdhms"

    total = Fraction(0)
    last_rank = -1
    for i, (number, unit) in enumerate(parts):
        rank = order.index(unit)
        if rank <= last_rank:  # strictly descending units, no repeats
            raise ValueError(text)
        last_rank = rank

        int_part = number.split(".", 1)[0]
        if len(int_part) > 1 and int_part[0] == "0":  # no leading zeros
            raise ValueError(text)
        if "." in number and i != len(parts) - 1:  # fraction only on last part
            raise ValueError(text)

        total += Fraction(number) * seconds_per[unit]

    if negative:
        total = -total

    sign = -1 if total < 0 else 1
    magnitude = -total if total < 0 else total
    # halves round away from zero
    return sign * int(magnitude + Fraction(1, 2))


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    ordered = sorted(intervals)
    out = [list(ordered[0])]
    for s, e in ordered[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
