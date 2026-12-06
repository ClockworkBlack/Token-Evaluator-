import math
import re
from fractions import Fraction


def _parse_semver(v):
    core_and_pre = v.split("+", 1)[0]  # build metadata never affects precedence
    if "-" in core_and_pre:
        core, pre = core_and_pre.split("-", 1)  # core has no hyphens, so this is the first one
        pre_ids = pre.split(".")
    else:
        core = core_and_pre
        pre_ids = None
    major, minor, patch = [int(x) for x in core.split(".")]
    return (major, minor, patch), pre_ids


def _compare_identifiers(x, y):
    for p, q in zip(x, y):
        p_num = p.isdigit()
        q_num = q.isdigit()
        if p_num and q_num:
            p_val, q_val = int(p), int(q)
            if p_val != q_val:
                return -1 if p_val < q_val else 1
        elif p_num != q_num:
            # numeric identifiers have lower precedence than alphanumeric ones
            return -1 if p_num else 1
        elif p != q:
            return -1 if p < q else 1
    if len(x) != len(y):
        # a longer set of identifiers wins when all preceding ones are equal
        return -1 if len(x) < len(y) else 1
    return 0


def compare_semver(a: str, b: str) -> int:
    core_a, pre_a = _parse_semver(a)
    core_b, pre_b = _parse_semver(b)
    if core_a != core_b:
        return -1 if core_a < core_b else 1
    if pre_a is None and pre_b is None:
        return 0
    if pre_a is None:
        return 1  # a release outranks its pre-releases
    if pre_b is None:
        return -1
    return _compare_identifiers(pre_a, pre_b)


_DURATION_PART = re.compile(r"(0|[1-9][0-9]*)(?:\.([0-9]+))?([wdhms])")
_UNIT_RANK = {"w": 0, "d": 1, "h": 2, "m": 3, "s": 4}
_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_duration(text: str) -> int:
    if not isinstance(text, str):
        raise ValueError("duration must be a string")
    negative = text.startswith("-")
    body = text[1:] if negative else text
    if not body:
        raise ValueError(f"invalid duration: {text!r}")

    total = Fraction(0)
    pos = 0
    last_rank = -1
    while pos < len(body):
        m = _DURATION_PART.match(body, pos)
        if m is None:
            raise ValueError(f"invalid duration: {text!r}")
        frac_text, unit = m.group(2), m.group(3)
        if frac_text is not None and m.end() != len(body):
            raise ValueError(f"only the last part may have a fraction: {text!r}")
        rank = _UNIT_RANK[unit]
        if rank <= last_rank:
            raise ValueError(f"units must be strictly descending and unique: {text!r}")
        last_rank = rank
        value = Fraction(m.group(0)[:-1])  # number without its unit letter
        total += value * _UNIT_SECONDS[unit]
        pos = m.end()

    rounded = math.floor(total + Fraction(1, 2))  # halves away from zero, since total >= 0
    return -rounded if negative else rounded


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    ordered = sorted(([s, e] for s, e in intervals), key=lambda iv: (iv[0], iv[1]))
    out = [ordered[0]]
    for s, e in ordered[1:]:
        if s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
