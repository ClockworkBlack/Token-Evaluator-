"""Money helpers: exact decimals."""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext

from .errors import require

CENT = Decimal("0.01")
PREC = 100  # working precision for exact money arithmetic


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
    if not isinstance(amount, Decimal):
        amount = D(amount)
    with localcontext() as ctx:
        ctx.prec = PREC
        return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def fmt(amount):
    """Two decimals, as a str."""
    return "{:.2f}".format(round_cents(amount))
