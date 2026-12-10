"""Pay of one shift."""
from . import money, rates, shifts
from .errors import require


def shift_pay(shift, config, overtime_seconds=0):
    """See README."""
    s = shifts.parse(shift, 0)
    v = overtime_seconds
    require(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= s.seconds, "bad overtime_seconds")
    return money.fmt(rates.rate_table(config)[s.kind](s.seconds, v))
