"""Money helpers: exact decimals."""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from .errors import require

CENT = Decimal("0.01")


def D(value):
    """Decimal from a str or an int (never from a float)."""
    require(isinstance(value, (str, int)) and not isinstance(value, bool), "bad number %r" % (value,))
    try:
        d = Decimal(value)
    except InvalidOperation:
        raise ValueError("bad number %r" % (value,))
    require(d.is_finite(), "bad number %r" % (value,))
    return d


def round_cents(amount):
    """Round a Decimal to cents, halves away from zero (see README)."""
    try:
        return Decimal(amount).quantize(CENT, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        raise ValueError("amount out of range")


def fmt(amount):
    """Two decimals, as a str."""
    return format(round_cents(amount), "f")
