"""Money helpers: exact decimals."""
import math
import re
from decimal import Decimal
from fractions import Fraction

from .errors import require

_DEC = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)\Z")


def D(value):
    """Decimal from a decimal str or an int (never from a float)."""
    if isinstance(value, bool):
        raise ValueError("bad number %r" % (value,))
    if isinstance(value, int):
        return Decimal(value)
    require(isinstance(value, str) and _DEC.match(value) is not None, "bad number %r" % (value,))
    return Decimal(value)


def round_cents(amount):
    """Round an exact amount (Decimal or Fraction) to cents, halves away from zero.
    Returns a Decimal with two decimals."""
    x = amount if isinstance(amount, Fraction) else Fraction(amount)
    k = math.floor(abs(x) * 100 + Fraction(1, 2))
    if x < 0:
        k = -k
    return Decimal(k).scaleb(-2)


def fmt(amount):
    """Two decimals, as a str."""
    return "{:.2f}".format(round_cents(amount))
