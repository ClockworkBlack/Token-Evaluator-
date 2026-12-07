import re
from fractions import Fraction


def compare_semver(a, b):
    def parse(v):
        v = v.strip()
        core, _, _build = v.partition("+")
        main, _, pre = core.partition("-")
        nums = [int(x) for x in main.split(".")]
        pre_ids = pre.split(".") if pre else []
        return nums, pre_ids

    def cmp(x, y):
        return (x > y) - (x < y)

    na, pa = parse(a)
    nb, pb = parse(b)
    for x, y in zip(na, nb):
        c = cmp(x, y)
        if c:
            return c
    # A version without a pre-release has higher precedence.
    if not pa and not pb:
        return 0
    if not pa:
        return 1
    if not pb:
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


_PART_RE = re.compile(r"([0-9]+)(?:\.([0-9]+))?([wdhms])")
_UNITS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_ORDER = "wdhms"


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("duration must be a string")
    s = text
    negative = False
    if s.startswith("-"):
        negative = True
        s = s[1:]
    if not s:
        raise ValueError("empty duration")
    pos = 0
    parts = []
    while pos < len(s):
        m = _PART_RE.match(s, pos)
        if not m:
            raise ValueError("invalid duration: %r" % text)
        parts.append(m.groups())
        pos = m.end()
    if not parts:
        raise ValueError("invalid duration: %r" % text)
    last_idx = -1
    total = Fraction(0)
    for i, (ip, fp, unit) in enumerate(parts):
        idx = _ORDER.index(unit)
        if idx <= last_idx:
            raise ValueError("units out of order or repeated: %r" % text)
        last_idx = idx
        if len(ip) > 1 and ip[0] == "0":
            raise ValueError("leading zeros not allowed: %r" % text)
        if fp is not None and i != len(parts) - 1:
            raise ValueError("only the last part may have a fraction: %r" % text)
        value = Fraction(int(ip))
        if fp is not None:
            value += Fraction(int(fp), 10 ** len(fp))
        total += value * _UNITS[unit]
    # Round half away from zero (total is non-negative here).
    result = (total + Fraction(1, 2)).__floor__()
    return -result if negative else result


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    items = sorted([list(iv) for iv in intervals], key=lambda iv: (iv[0], iv[1]))
    if not items:
        return []
    out = [[items[0][0], items[0][1]]]
    for s, e in items[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
