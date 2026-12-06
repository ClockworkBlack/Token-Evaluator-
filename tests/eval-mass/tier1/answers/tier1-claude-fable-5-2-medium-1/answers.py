import re
from fractions import Fraction


# ---------- B1 ----------
def compare_semver(a, b):
    def parse(v):
        v = v.strip().split("+", 1)[0]
        if "-" in v:
            core, pre = v.split("-", 1)
            pre_ids = pre.split(".")
        else:
            core, pre_ids = v, None
        nums = [int(x) for x in core.split(".")]
        return nums, pre_ids

    def cmp(x, y):
        return (x > y) - (x < y)

    na, pa = parse(a)
    nb, pb = parse(b)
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


# ---------- B2 ----------
_DUR_PART = r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?[wdhms]"
_DUR_FULL = re.compile(r"-?(?:" + _DUR_PART + r")+")
_DUR_TOKEN = re.compile(r"(0|[1-9][0-9]*)(?:\.([0-9]+))?([wdhms])")
_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_UNIT_ORDER = "wdhms"


def parse_duration(text):
    if not isinstance(text, str) or not _DUR_FULL.fullmatch(text):
        raise ValueError("invalid duration: %r" % (text,))
    negative = text.startswith("-")
    body = text[1:] if negative else text
    parts = _DUR_TOKEN.findall(body)
    if not parts:
        raise ValueError("invalid duration: %r" % (text,))
    total = Fraction(0)
    last_idx = -1
    for i, (whole, frac, unit) in enumerate(parts):
        idx = _UNIT_ORDER.index(unit)
        if idx <= last_idx:
            raise ValueError("units out of order or repeated: %r" % (text,))
        last_idx = idx
        if frac:
            if i != len(parts) - 1:
                raise ValueError("fraction only allowed on last part: %r" % (text,))
            value = Fraction(int(whole)) + Fraction(int(frac), 10 ** len(frac))
        else:
            value = Fraction(int(whole))
        total += value * _UNIT_SECONDS[unit]
    # round half away from zero (total is non-negative here)
    result = int((total * 2 + 1) // 2)
    return -result if negative else result


# ---------- B3 ----------
def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    out = []
    for s, e in sorted((iv[0], iv[1]) for iv in intervals):
        if out and s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


# ---------- C answers ----------
ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
