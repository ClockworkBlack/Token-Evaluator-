import re
from fractions import Fraction

_ASCII_DIGITS = set("0123456789")


def _is_numeric(s):
    return len(s) > 0 and all(c in _ASCII_DIGITS for c in s)


def compare_semver(a, b):
    def parse(v):
        v = v.split("+", 1)[0]
        if "-" in v:
            core, pre = v.split("-", 1)
            pre_ids = pre.split(".")
        else:
            core, pre_ids = v, []
        nums = tuple(int(x) for x in core.split("."))
        return nums, pre_ids

    na, pa = parse(a)
    nb, pb = parse(b)
    if na != nb:
        return -1 if na < nb else 1
    if not pa and not pb:
        return 0
    if not pa:
        return 1
    if not pb:
        return -1
    for x, y in zip(pa, pb):
        xn = _is_numeric(x)
        yn = _is_numeric(y)
        if xn and yn:
            ix, iy = int(x), int(y)
            if ix != iy:
                return -1 if ix < iy else 1
        elif xn:
            return -1
        elif yn:
            return 1
        else:
            if x != y:
                return -1 if x < y else 1
    if len(pa) != len(pb):
        return -1 if len(pa) < len(pb) else 1
    return 0


_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_UNIT_ORDER = "wdhms"
_PART_RE = re.compile(r"(0|[1-9][0-9]*)(?:\.([0-9]+))?([wdhms])")


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("duration must be a string")
    pos = 0
    n = len(text)
    negative = False
    if pos < n and text[pos] == "-":
        negative = True
        pos += 1
    if pos >= n:
        raise ValueError("invalid duration: %r" % (text,))
    total = Fraction(0)
    last_rank = -1
    while pos < n:
        m = _PART_RE.match(text, pos)
        if m is None:
            raise ValueError("invalid duration: %r" % (text,))
        int_part, frac_part, unit = m.group(1), m.group(2), m.group(3)
        rank = _UNIT_ORDER.index(unit)
        if rank <= last_rank:
            raise ValueError("units out of order or repeated: %r" % (text,))
        last_rank = rank
        value = Fraction(int(int_part))
        if frac_part is not None:
            if m.end() != n:
                raise ValueError("only the last part may have a fraction: %r" % (text,))
            value += Fraction(int(frac_part), 10 ** len(frac_part))
        total += value * _UNIT_SECONDS[unit]
        pos = m.end()
    # total is non-negative; round half away from zero
    rounded = (total + Fraction(1, 2)).__floor__()
    rounded = int(rounded)
    return -rounded if negative else rounded


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    srt = sorted(([iv[0], iv[1]] for iv in intervals), key=lambda iv: (iv[0], iv[1]))
    out = [[srt[0][0], srt[0][1]]]
    for s, e in srt[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
