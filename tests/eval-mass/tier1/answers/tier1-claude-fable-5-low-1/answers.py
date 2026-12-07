import re
import math
from fractions import Fraction


def compare_semver(a, b):
    def parse(v):
        v = v.split('+', 1)[0]
        if '-' in v:
            core, pre = v.split('-', 1)
            pre = pre.split('.')
        else:
            core, pre = v, None
        return [int(x) for x in core.split('.')], pre

    ca, pa = parse(a)
    cb, pb = parse(b)
    if ca != cb:
        return -1 if ca < cb else 1
    if pa is None and pb is None:
        return 0
    if pa is None:
        return 1
    if pb is None:
        return -1
    for x, y in zip(pa, pb):
        if x == y:
            continue
        xn, yn = x.isdigit(), y.isdigit()
        if xn and yn:
            return -1 if int(x) < int(y) else 1
        if xn:
            return -1
        if yn:
            return 1
        return -1 if x < y else 1
    if len(pa) == len(pb):
        return 0
    return -1 if len(pa) < len(pb) else 1


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("not a string")
    s = text
    neg = False
    if s.startswith("-"):
        neg = True
        s = s[1:]
    m = re.fullmatch(r'(?:(\d+(?:\.\d+)?)([wdhms]))+', s)
    if not m:
        raise ValueError("invalid duration: %r" % text)
    parts = re.findall(r'(\d+(?:\.\d+)?)([wdhms])', s)
    units = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    order = "wdhms"
    last_idx = -1
    total = Fraction(0)
    for i, (num, unit) in enumerate(parts):
        idx = order.index(unit)
        if idx <= last_idx:
            raise ValueError("units out of order or repeated")
        last_idx = idx
        if '.' in num:
            if i != len(parts) - 1:
                raise ValueError("fraction only allowed in last part")
            ip, fp = num.split('.')
        else:
            ip, fp = num, None
        if ip != "0" and ip.startswith("0"):
            raise ValueError("leading zeros not allowed")
        total += Fraction(num) * units[unit]
    rounded = math.floor(total + Fraction(1, 2))
    # halves round away from zero: total is non-negative here, sign applied after
    if total + Fraction(1, 2) == rounded and (total * 2) % 1 != 0:
        pass
    result = rounded
    return -result if neg else result


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    ivs = sorted([s, e] for s, e in intervals)
    out = [ivs[0]]
    for s, e in ivs[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
