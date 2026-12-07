import re


def compare_semver(a, b):
    def split(v):
        v = v.split("+", 1)[0]
        if "-" in v:
            core, pre = v.split("-", 1)
        else:
            core, pre = v, None
        nums = [int(x) for x in core.split(".")]
        return nums, pre

    na, pa = split(a)
    nb, pb = split(b)
    for x, y in zip(na, nb):
        if x != y:
            return -1 if x < y else 1
    # cores equal; handle prerelease precedence
    if pa is None and pb is None:
        return 0
    if pa is None:
        return 1  # no prerelease has higher precedence
    if pb is None:
        return -1
    ida = pa.split(".")
    idb = pb.split(".")
    for ca, cb in zip(ida, idb):
        da = ca.isdigit()
        db = cb.isdigit()
        if da and db:
            ia, ib = int(ca), int(cb)
            if ia != ib:
                return -1 if ia < ib else 1
        elif da != db:
            return -1 if da else 1  # numeric < alphanumeric
        else:
            if ca != cb:
                return -1 if ca < cb else 1
    if len(ida) != len(idb):
        return -1 if len(ida) < len(idb) else 1
    return 0


def parse_duration(text):
    if not isinstance(text, str) or text == "":
        raise ValueError("invalid duration")
    neg = False
    s = text
    if s.startswith("-"):
        neg = True
        s = s[1:]
    if s == "":
        raise ValueError("invalid duration")

    unit_seconds = {
        "w": 7 * 24 * 3600,
        "d": 24 * 3600,
        "h": 3600,
        "m": 60,
        "s": 1,
    }
    order = ["w", "d", "h", "m", "s"]

    num_re = re.compile(r"(0|[1-9][0-9]*)(\.[0-9]+)?")
    int_re = re.compile(r"0|[1-9][0-9]*")

    from fractions import Fraction

    total = Fraction(0)
    pos = 0
    last_order = -1
    seen_fraction = False
    parts = 0
    n = len(s)
    while pos < n:
        if seen_fraction:
            raise ValueError("fraction only in last part")
        c = s[pos]
        # try to match number (with optional fraction) then unit
        # fraction allowed only if this is the last part
        # First match integer part
        m = int_re.match(s, pos)
        if not m:
            raise ValueError("invalid number")
        intpart = m.group(0)
        p = m.end()
        fracpart = None
        if p < n and s[p] == ".":
            fm = re.compile(r"\.[0-9]+").match(s, p)
            if not fm:
                raise ValueError("invalid fraction")
            fracpart = fm.group(0)
            p = fm.end()
            seen_fraction = True
        if p >= n:
            raise ValueError("missing unit")
        unit = s[p]
        if unit not in unit_seconds:
            raise ValueError("invalid unit")
        uidx = order.index(unit)
        if uidx <= last_order:
            raise ValueError("units out of order")
        last_order = uidx
        value = Fraction(intpart)
        if fracpart:
            value += Fraction(fracpart[1:]) / (10 ** len(fracpart[1:]))
        total += value * unit_seconds[unit]
        pos = p + 1
        parts += 1

    if parts == 0:
        raise ValueError("no parts")

    # round half away from zero
    floor = total.numerator // total.denominator
    frac = total - floor
    if frac < Fraction(1, 2):
        result = floor
    elif frac > Fraction(1, 2):
        result = floor + 1
    else:
        result = floor + 1  # positive total, half rounds away from zero (up)
    if neg:
        result = -result
    return result


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    items = sorted([list(iv) for iv in intervals])
    out = [list(items[0])]
    for s, e in items[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
