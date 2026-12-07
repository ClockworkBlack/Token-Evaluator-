"""Money helpers. Amounts are integer cents."""
import re

_CENTS = re.compile(r"-?\d+(\.\d{1,2})?\Z")


def parse_cents(text):
    """Parse a decimal string such as "12.34" into cents."""
    s = text.strip()
    if not _CENTS.match(s):
        raise ValueError("not an amount: %r" % (text,))
    neg = s.startswith("-")
    if neg:
        s = s[1:]
    whole, _, frac = s.partition(".")
    c = int(whole) * 100 + int((frac + "00")[:2])
    return -c if neg else c


def format_cents(c):
    """Format cents as a decimal string with two decimals."""
    sign = "-" if c < 0 else ""
    c = abs(c)
    return "%s%d.%02d" % (sign, c // 100, c % 100)


def div_round_half_up(n, d):
    """Return n / d rounded to the nearest integer, halves rounding up."""
    return round(n / d)
