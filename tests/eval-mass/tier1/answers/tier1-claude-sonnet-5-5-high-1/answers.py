import re
from fractions import Fraction


# ---------------------------------------------------------------- B1
def _split_semver(v):
    v = v.split("+", 1)[0]
    if "-" in v:
        core, pre = v.split("-", 1)
        pre_ids = pre.split(".")
    else:
        core, pre_ids = v, None
    major, minor, patch = (int(x) for x in core.split("."))
    return (major, minor, patch), pre_ids


def compare_semver(a, b):
    core_a, pre_a = _split_semver(a)
    core_b, pre_b = _split_semver(b)
    if core_a != core_b:
        return -1 if core_a < core_b else 1
    if pre_a is None and pre_b is None:
        return 0
    if pre_a is None:
        return 1
    if pre_b is None:
        return -1
    for x, y in zip(pre_a, pre_b):
        xn, yn = x.isdigit(), y.isdigit()
        if xn and yn:
            xi, yi = int(x), int(y)
            if xi != yi:
                return -1 if xi < yi else 1
        elif xn:
            return -1
        elif yn:
            return 1
        else:
            if x != y:
                return -1 if x < y else 1
    if len(pre_a) != len(pre_b):
        return -1 if len(pre_a) < len(pre_b) else 1
    return 0


# ---------------------------------------------------------------- B2
_NUM = r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?"
_FULL = re.compile(r"(?:" + _NUM + r"[wdhms])+")
_TOKEN = re.compile(r"(" + _NUM + r")([wdhms])")
_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_UNIT_ORDER = {"w": 0, "d": 1, "h": 2, "m": 3, "s": 4}


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("duration must be a string")
    neg = False
    body = text
    if body.startswith("-"):
        neg = True
        body = body[1:]
    if not _FULL.fullmatch(body):
        raise ValueError("invalid duration: %r" % (text,))
    tokens = _TOKEN.findall(body)
    total = Fraction(0)
    last_order = -1
    for i, (num, unit) in enumerate(tokens):
        order = _UNIT_ORDER[unit]
        if order <= last_order:
            raise ValueError("units out of order or repeated: %r" % (text,))
        last_order = order
        if "." in num and i != len(tokens) - 1:
            raise ValueError("fraction only allowed in last part: %r" % (text,))
        total += Fraction(num) * _UNIT_SECONDS[unit]
    # round half away from zero (total is non-negative here)
    result = int((total + Fraction(1, 2)) // 1)
    return -result if neg else result


# ---------------------------------------------------------------- B3
def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    items = sorted(([iv[0], iv[1]] for iv in intervals), key=lambda iv: (iv[0], iv[1]))
    out = [items[0]]
    for s, e in items[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
