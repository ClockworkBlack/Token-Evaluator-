import re
from fractions import Fraction


# ---------------------------------------------------------------- B1

def _parse_semver(v):
    v = v.split("+", 1)[0]  # build metadata is ignored for precedence
    if "-" in v:
        core, pre = v.split("-", 1)
        pre_ids = pre.split(".")
    else:
        core, pre_ids = v, None
    major, minor, patch = (int(x) for x in core.split("."))
    return (major, minor, patch), pre_ids


def _is_numeric_id(s):
    return s.isascii() and s.isdigit()


def _cmp_ident(x, y):
    xn, yn = _is_numeric_id(x), _is_numeric_id(y)
    if xn and yn:
        xi, yi = int(x), int(y)
        return (xi > yi) - (xi < yi)
    if xn:          # numeric identifiers have lower precedence
        return -1
    if yn:
        return 1
    return (x > y) - (x < y)  # ASCII lexical order


def compare_semver(a, b):
    core_a, pre_a = _parse_semver(a)
    core_b, pre_b = _parse_semver(b)
    if core_a != core_b:
        return -1 if core_a < core_b else 1
    if pre_a is None and pre_b is None:
        return 0
    if pre_a is None:   # a release outranks any of its pre-releases
        return 1
    if pre_b is None:
        return -1
    for x, y in zip(pre_a, pre_b):
        c = _cmp_ident(x, y)
        if c:
            return c
    if len(pre_a) == len(pre_b):
        return 0
    return -1 if len(pre_a) < len(pre_b) else 1


# ---------------------------------------------------------------- B2

_NUM = r"((?:0|[1-9][0-9]*)(?:\.[0-9]+)?)"
_DUR_RE = re.compile(
    r"(-)?"
    r"(?:" + _NUM + r"w)?"
    r"(?:" + _NUM + r"d)?"
    r"(?:" + _NUM + r"h)?"
    r"(?:" + _NUM + r"m)?"
    r"(?:" + _NUM + r"s)?"
)
_MULTS = (7 * 86400, 86400, 3600, 60, 1)


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("duration must be a string")
    m = _DUR_RE.fullmatch(text)
    if m is None:
        raise ValueError("invalid duration: %r" % (text,))
    parts = [(m.group(i + 2), _MULTS[i]) for i in range(5) if m.group(i + 2) is not None]
    if not parts:
        raise ValueError("invalid duration: %r" % (text,))
    for g, _ in parts[:-1]:
        if "." in g:
            raise ValueError("only the last part may have a fraction")
    total = sum((Fraction(g) * mult for g, mult in parts), Fraction(0))
    rounded = int((total + Fraction(1, 2)) // 1)  # halves away from zero (total >= 0)
    return -rounded if m.group(1) else rounded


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
        last = out[-1]
        if s <= last[1]:
            if e > last[1]:
                last[1] = e
        else:
            out.append([s, e])
    return out


# ---------------------------------------------------------------- C

ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
