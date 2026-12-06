import re

# ---------------------------------------------------------------- B1


def _cmp(x, y):
    return (x > y) - (x < y)


def _is_numeric(ident):
    return ident.isascii() and ident.isdigit()


def _cmp_numeric(x, y):
    # Compare digit strings exactly, without int(), so very long
    # identifiers are handled correctly.
    x = x.lstrip("0")
    y = y.lstrip("0")
    if len(x) != len(y):
        return -1 if len(x) < len(y) else 1
    return _cmp(x, y)


def _split_semver(version):
    version = version.split("+", 1)[0]  # build metadata is ignored
    pre = None
    if "-" in version:
        version, pre_text = version.split("-", 1)
        pre = pre_text.split(".")
    return version.split("."), pre


def compare_semver(a, b):
    core_a, pre_a = _split_semver(a)
    core_b, pre_b = _split_semver(b)

    for x, y in zip(core_a, core_b):
        c = _cmp_numeric(x, y)
        if c:
            return c

    # A version without a pre-release outranks one with a pre-release.
    if pre_a is None and pre_b is None:
        return 0
    if pre_a is None:
        return 1
    if pre_b is None:
        return -1

    for x, y in zip(pre_a, pre_b):
        x_num, y_num = _is_numeric(x), _is_numeric(y)
        if x_num and y_num:
            c = _cmp_numeric(x, y)
        elif x_num:
            c = -1  # numeric identifiers rank below alphanumeric ones
        elif y_num:
            c = 1
        else:
            c = _cmp(x, y)  # ASCII order
        if c:
            return c

    # All shared identifiers equal: the longer pre-release ranks higher.
    return _cmp(len(pre_a), len(pre_b))


# ---------------------------------------------------------------- B2

_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_UNIT_ORDER = {"w": 0, "d": 1, "h": 2, "m": 3, "s": 4}
_PART_RE = re.compile(r"(0|[1-9][0-9]*)(?:\.([0-9]+))?([wdhms])")


def parse_duration(text):
    if not isinstance(text, str):
        raise ValueError("duration must be a string")
    negative = text.startswith("-")
    body = text[1:] if negative else text
    if not body:
        raise ValueError("empty duration: %r" % (text,))

    pos = 0
    last_rank = -1
    whole = 0         # exact seconds from the parts before a fractional one
    num, den = 0, 1   # the fractional last part, as seconds = num / den
    while pos < len(body):
        m = _PART_RE.match(body, pos)
        if m is None:
            raise ValueError("invalid duration: %r" % (text,))
        int_part, frac_part, unit = m.groups()
        rank = _UNIT_ORDER[unit]
        if rank <= last_rank:
            raise ValueError("units repeated or out of order: %r" % (text,))
        last_rank = rank
        pos = m.end()
        secs = _UNIT_SECONDS[unit]
        if frac_part is None:
            whole += int(int_part) * secs
        else:
            if pos != len(body):
                raise ValueError(
                    "only the last part may have a fraction: %r" % (text,)
                )
            den = 10 ** len(frac_part)
            num = (int(int_part) * den + int(frac_part)) * secs

    # Exact total = (whole * den + num) / den; round half up on the
    # magnitude, then apply the sign (i.e. halves go away from zero).
    total_num = whole * den + num
    rounded = (2 * total_num + den) // (2 * den)
    return -rounded if negative else rounded


# ---------------------------------------------------------------- B3


def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    ordered = sorted(([s, e] for s, e in intervals), key=lambda p: p[0])
    out = []
    for s, e in ordered:
        if out and s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


# ---------------------------------------------------------------- C

# C1: A beats B in both segments (city 93.1% vs 86.7%, rural 73.0% vs 68.75%),
#     so with 60% rural A's expected on-time rate is ~81.0% vs B's ~75.9%.
# C2: total work is 32 h on 2 workers, so >= 16 h; a 16 h schedule exists:
#     W1: A0-4, D4-9, C9-11, G11-13, I13-16; W2: B0-3, E3-7, F7-10, H10-16.
# C3: in UTC the window holds FAILED logins from ana, ben, dev, gus, ivy,
#     jon, lee.
ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
