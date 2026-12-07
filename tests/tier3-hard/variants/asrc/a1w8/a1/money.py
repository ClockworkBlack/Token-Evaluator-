import re
from decimal import Decimal, ROUND_HALF_UP

_PLAIN = re.compile(r"^-?[0-9]+(\.[0-9]{1,2})?$")


def to_cents(text):
    """Parse text into integer cents."""
    text = text.strip()
    if not _PLAIN.match(text):
        raise ValueError("not a money amount: %r" % text)
    sign = -1 if text.startswith("-") else 1
    whole, _, frac = text.lstrip("-").partition(".")
    return sign * (int(whole) * 100 + int((frac + "00")[:2]))


def round_half_away(x):
    """Round a Decimal to an int."""
    return int(x.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def format_cents(cents):
    """Format integer cents as text."""
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(cents), 100)
    return "%s%s.%02d" % (sign, "{:,}".format(whole), frac)
