import re
from fractions import Fraction


def compare_semver(a: str, b: str) -> int:
    def parse(v):
        v = v.split('+', 1)[0]
        if '-' in v:
            core, pre = v.split('-', 1)
        else:
            core, pre = v, None
        major, minor, patch = (int(x) for x in core.split('.'))
        return (major, minor, patch), pre

    def cmp_pre(pa, pb):
        if pa is None and pb is None:
            return 0
        if pa is None:
            return 1
        if pb is None:
            return -1
        ids_a = pa.split('.')
        ids_b = pb.split('.')
        for ia, ib in zip(ids_a, ids_b):
            if ia == ib:
                continue
            a_num = ia.isdigit()
            b_num = ib.isdigit()
            if a_num and b_num:
                na, nb = int(ia), int(ib)
                if na != nb:
                    return -1 if na < nb else 1
            elif a_num and not b_num:
                return -1
            elif not a_num and b_num:
                return 1
            else:
                return -1 if ia < ib else 1
        if len(ids_a) == len(ids_b):
            return 0
        return -1 if len(ids_a) < len(ids_b) else 1

    core_a, pre_a = parse(a)
    core_b, pre_b = parse(b)
    if core_a != core_b:
        return -1 if core_a < core_b else 1
    return cmp_pre(pre_a, pre_b)


_UNIT_ORDER = ['w', 'd', 'h', 'm', 's']
_UNIT_SECONDS = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
_PART_RE = re.compile(r'(0|[1-9]\d*)(?:\.(\d+))?([wdhms])')


def _round_half_up(frac: Fraction) -> int:
    n, d = frac.numerator, frac.denominator
    q, r = divmod(n, d)
    if 2 * r >= d:
        q += 1
    return q


def parse_duration(text: str) -> int:
    if not isinstance(text, str) or text == '':
        raise ValueError("empty duration")

    s = text
    neg = False
    if s.startswith('-'):
        neg = True
        s = s[1:]
    if s == '':
        raise ValueError("no parts")

    parts = []
    pos = 0
    while pos < len(s):
        m = _PART_RE.match(s, pos)
        if not m:
            raise ValueError(f"invalid duration: {text!r}")
        int_part, frac_part, unit = m.groups()
        parts.append((unit, int_part, frac_part))
        pos = m.end()

    if not parts:
        raise ValueError("no parts")

    last_idx = -1
    for unit, _, _ in parts:
        idx = _UNIT_ORDER.index(unit)
        if idx <= last_idx:
            raise ValueError("units out of order or repeated")
        last_idx = idx

    for unit, int_part, frac_part in parts[:-1]:
        if frac_part is not None:
            raise ValueError("fraction only allowed on last part")

    total = Fraction(0)
    for unit, int_part, frac_part in parts:
        value = Fraction(int(int_part))
        if frac_part is not None:
            value += Fraction(int(frac_part), 10 ** len(frac_part))
        total += value * _UNIT_SECONDS[unit]

    rounded = _round_half_up(total)
    return -rounded if neg else rounded


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    if not intervals:
        return []
    ordered = sorted(intervals, key=lambda iv: (iv[0], iv[1]))
    out = [list(ordered[0])]
    for s, e in ordered[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
