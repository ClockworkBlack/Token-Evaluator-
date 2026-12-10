"""Money helpers: exact decimals."""
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

from .errors import require

CENT = Decimal("0.01")
_NUM = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)\Z")


def D(value):
    """Decimal from a str or an int (never from a float)."""
    require(isinstance(value, (str, int)) and not isinstance(value, bool), "bad number %r" % (value,))
    if isinstance(value, str):
        require(_NUM.match(value) is not None, "bad number %r" % (value,))
    try:
        d = Decimal(value)
    except InvalidOperation:
        raise ValueError("bad number %r" % (value,))
    require(d.is_finite(), "bad number %r" % (value,))
    return d


def round_cents(amount):
    """Round a Decimal to cents, halves away from zero (see README)."""
    with localcontext() as ctx:
        ctx.prec = 200
        return Decimal(amount).quantize(CENT, rounding=ROUND_HALF_UP)


def fmt(amount):
    """Two decimals, as a str."""
    with localcontext() as ctx:
        ctx.prec = 200
        value = round_cents(amount) + Decimal("0")
    return "{:.2f}".format(value)
