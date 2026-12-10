"""Pay rates per kind of shift."""
from decimal import localcontext

from . import config as cfg, money


def rate_table(config):
    """kind -> function(seconds, overtime_seconds) giving the unrounded pay of a shift."""
    base, mults, _tz, _after, ot = cfg.check(config)
    table = {}

    def make(m):
        def unrounded(s, v):
            with localcontext() as ctx:
                ctx.prec = money.PREC
                return ((s - v) * base * m + v * base * m * ot) / 3600
        return unrounded

    for kind in cfg.KINDS:
        table[kind] = make(mults[kind])
    return table
