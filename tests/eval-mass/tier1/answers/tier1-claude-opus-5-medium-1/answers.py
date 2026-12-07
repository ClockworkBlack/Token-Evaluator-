import re
from fractions import Fraction


# ---------- B1 ----------

def _semver_split(v):
    core = v.split("+", 1)[0]
    if "-" in core:
        main, pre = core.split("-", 1)
    else:
        main, pre = core, None
    major, minor, patch = (int(x) for x in main.split("."))
    pre_ids = pre.split(".") if pre is not None and pre != "" else None
    return (major, minor, patch), pre_ids


def _cmp(x, y):
    return -1 if x < y else (1 if x > y else 0)


def compare_semver(a, b):
    """Compare two SemVer 2.0.0 strings; build metadata is ignored."""
    (ca, pa) = _semver_split(a)
    (cb, pb) = _semver_split(b)
    c = _cmp(ca, cb)
    if c != 0:
        return c
    if pa is None and pb is None:
        return 0
    if pa is None:
        return 1
    if pb is None:
        return -1
    for ia, ib in zip(pa, pb):
        na = ia.isdigit()
        nb = ib.isdigit()
        if na and nb:
            c = _cmp(int(ia), int(ib))
        elif na:
            c = -1
        elif nb:
            c = 1
        else:
            c = _cmp(ia, ib)
        if c != 0:
            return c
    return _cmp(len(pa), len(pb))


# ---------- B2 ----------

_NUM = r"(?:0|[1-9][0-9]*)"
_DURATION_RE = re.compile(
    r"(-?)((?:" + _NUM + r"[wdhms])*)((?:" + _NUM + r"\.[0-9]+[wdhms])?)"
)
_PART_RE = re.compile(r"(" + _NUM + r")([wdhms])")
_FRAC_RE = re.compile(r"(" + _NUM + r"\.[0-9]+)([wdhms])")

_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_UNIT_ORDER = {"w": 0, "d": 1, "h": 2, "m": 3, "s": 4}


def parse_duration(text):
    """Convert a duration string such as '-1w2d3h4m5.5s' to whole seconds."""
    if not isinstance(text, str):
        raise ValueError("duration must be a string")
    m = _DURATION_RE.fullmatch(text)
    if m is None:
        raise ValueError("invalid duration: %r" % (text,))
    sign, ints, frac = m.group(1), m.group(2), m.group(3)
    parts = []
    for num, unit in _PART_RE.findall(ints):
        parts.append((Fraction(int(num)), unit))
    if frac:
        fm = _FRAC_RE.fullmatch(frac)
        whole, dec = fm.group(1).split(".")
        value = Fraction(int(whole)) + Fraction(int(dec), 10 ** len(dec))
        parts.append((value, fm.group(2)))
    if not parts:
        raise ValueError("invalid duration: %r" % (text,))
    last = -1
    for _, unit in parts:
        order = _UNIT_ORDER[unit]
        if order <= last:
            raise ValueError("units must be in strictly descending order")
        last = order
    total = Fraction(0)
    for value, unit in parts:
        total += value * _UNIT_SECONDS[unit]
    n, d = total.numerator, total.denominator
    secs = (2 * n + d) // (2 * d)  # round half away from zero (total >= 0)
    return -secs if sign == "-" else secs


# ---------- B3 ----------

def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    ordered = sorted((iv[0], iv[1]) for iv in intervals)
    out = [[ordered[0][0], ordered[0][1]]]
    for s, e in ordered[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
