import math
import re
from fractions import Fraction


def _semver_key(version):
    """Sort key implementing SemVer 2.0.0 precedence (build metadata ignored)."""
    main = version.split("+", 1)[0]
    core, _, pre = main.partition("-")
    numbers = tuple(int(part) for part in core.split("."))
    if not pre:
        # A normal version has higher precedence than any pre-release of it.
        return (numbers, 1, ())
    # Numeric identifiers compare numerically and rank below alphanumeric ones,
    # which compare in ASCII order (Python str comparison).
    ids = tuple(
        (0, int(part), "") if part.isdigit() else (1, 0, part)
        for part in pre.split(".")
    )
    # When all preceding identifiers are equal, the longer list ranks higher;
    # tuple comparison already does this.
    return (numbers, 0, ids)


def compare_semver(a, b):
    """Return -1, 0 or 1 according to Semantic Versioning 2.0.0 precedence."""
    ka, kb = _semver_key(a), _semver_key(b)
    return (ka > kb) - (ka < kb)


_DURATION_PART = re.compile(r"(0|[1-9][0-9]*)(\.[0-9]+)?([wdhms])")
_UNIT_RANK = {"w": 0, "d": 1, "h": 2, "m": 3, "s": 4}
_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_duration(text):
    """Convert a duration such as "-1w2d3h4m5s" or "1.5h" to whole seconds."""
    if not isinstance(text, str):
        raise ValueError("duration must be a string")
    negative = text.startswith("-")
    body = text[1:] if negative else text
    if not body:
        raise ValueError("empty duration")

    total = Fraction(0)
    previous_rank = -1
    pos = 0
    while pos < len(body):
        match = _DURATION_PART.match(body, pos)
        if match is None:
            raise ValueError(f"invalid duration: {text!r}")
        number, fraction, unit = match.group(1), match.group(2), match.group(3)
        if fraction is not None and match.end() != len(body):
            raise ValueError(f"only the last part may have a fraction: {text!r}")
        rank = _UNIT_RANK[unit]
        if rank <= previous_rank:
            raise ValueError(f"units must be strictly descending: {text!r}")
        previous_rank = rank
        total += Fraction(number + (fraction or "")) * _UNIT_SECONDS[unit]
        pos = match.end()

    # total is non-negative here; floor(x + 1/2) rounds halves away from zero.
    seconds = math.floor(total + Fraction(1, 2))
    return -seconds if negative else seconds


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    merged = []
    for start, end in sorted(intervals, key=lambda iv: iv[0]):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
