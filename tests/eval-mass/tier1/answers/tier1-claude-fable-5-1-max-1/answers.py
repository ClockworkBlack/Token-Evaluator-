from fractions import Fraction


# ---------------------------------------------------------------------------
# B1. Semantic Versioning 2.0.0 precedence
# ---------------------------------------------------------------------------
def compare_semver(a, b):
    """Return -1, 0 or 1 comparing SemVer 2.0.0 strings a and b by precedence."""

    def cmp(x, y):
        return (x > y) - (x < y)

    def is_numeric(ident):
        return ident.isascii() and ident.isdigit()

    def parse(version):
        version = version.strip()
        core_and_pre = version.split("+", 1)[0]          # build metadata is ignored
        if "-" in core_and_pre:
            core, pre = core_and_pre.split("-", 1)
            pre_ids = pre.split(".")
        else:
            core, pre_ids = core_and_pre, []
        nums = tuple(int(part) for part in core.split("."))
        return nums, pre_ids

    a_core, a_pre = parse(a)
    b_core, b_pre = parse(b)

    if a_core != b_core:
        return cmp(a_core, b_core)

    # Same major.minor.patch: a pre-release has lower precedence than the
    # normal version.
    if not a_pre and not b_pre:
        return 0
    if not a_pre:
        return 1
    if not b_pre:
        return -1

    for x, y in zip(a_pre, b_pre):
        if x == y:
            continue
        x_num, y_num = is_numeric(x), is_numeric(y)
        if x_num and y_num:
            return cmp(int(x), int(y))       # numeric identifiers: numerically
        if x_num:
            return -1                        # numeric < alphanumeric
        if y_num:
            return 1
        return cmp(x, y)                     # alphanumeric: ASCII lexical order

    # All shared identifiers equal: the longer pre-release list wins.
    return cmp(len(a_pre), len(b_pre))


# ---------------------------------------------------------------------------
# B2. Duration parsing
# ---------------------------------------------------------------------------
_UNIT_SECONDS = {"w": 7 * 86400, "d": 86400, "h": 3600, "m": 60, "s": 1}
_UNIT_ORDER = "wdhms"
_DIGITS = "0123456789"


def parse_duration(text):
    """Convert a duration string such as '1w2d3h4m5s' or '-1.5h' to whole seconds."""
    if not isinstance(text, str):
        raise ValueError("duration must be a string")

    s = text
    negative = False
    if s.startswith("-"):
        negative = True
        s = s[1:]
    if not s:
        raise ValueError("duration has no parts: %r" % (text,))

    total = Fraction(0)
    last_unit = -1
    i, n = 0, len(s)
    while i < n:
        # Integer part: ASCII digits, no leading zeros ("0" alone is fine).
        j = i
        while j < n and s[j] in _DIGITS:
            j += 1
        int_part = s[i:j]
        if not int_part:
            raise ValueError("expected a number in %r" % (text,))
        if len(int_part) > 1 and int_part[0] == "0":
            raise ValueError("leading zeros are not allowed in %r" % (text,))

        # Optional fraction: digits "." digits.
        frac_part = None
        if j < n and s[j] == ".":
            k = j + 1
            while k < n and s[k] in _DIGITS:
                k += 1
            frac_part = s[j + 1:k]
            if not frac_part:
                raise ValueError("invalid fraction in %r" % (text,))
            j = k

        # Unit, strictly descending and at most once each.
        if j >= n or s[j] not in _UNIT_SECONDS:
            raise ValueError("expected a unit in %r" % (text,))
        unit = s[j]
        unit_index = _UNIT_ORDER.index(unit)
        if unit_index <= last_unit:
            raise ValueError("units must be strictly descending in %r" % (text,))
        last_unit = unit_index
        j += 1

        # Only the final part may carry a fraction.
        if frac_part is not None and j != n:
            raise ValueError("only the last part may have a fraction in %r" % (text,))

        value = Fraction(int(int_part))
        if frac_part is not None:
            value += Fraction(int(frac_part), 10 ** len(frac_part))
        total += value * _UNIT_SECONDS[unit]
        i = j

    # total >= 0 here; round half away from zero == floor(total + 1/2).
    result = (2 * total.numerator + total.denominator) // (2 * total.denominator)
    return -result if negative else result


# ---------------------------------------------------------------------------
# B3. Interval merging (corrected)
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# C1-C3 answers
# ---------------------------------------------------------------------------
# C1: A beats B in both city (93.1% vs 86.7%) and rural (73.0% vs 68.8%) delivery;
#     B's better overall rate came from a city-heavy mix. With 60% rural, A wins.
# C2: Total work is 32 hours on 2 workers, so 16 is a lower bound, and a schedule
#     achieves it: W1 = A(0-4) D(4-9) C(9-11) G(11-13) I(13-16);
#                  W2 = B(0-3) E(3-7) F(7-10) H(10-16).
# C3: FAILED logins in [13:55:00Z, 14:05:00Z): ana, ben, dev, gus, ivy, jon, lee.
ANSWERS = {"c1": "A", "c2": 16, "c3": 7}
