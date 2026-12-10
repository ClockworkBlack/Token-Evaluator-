"""Pay rates per kind of shift."""
from decimal import localcontext

from . import config as cfg


def _mk(base, m, ot):
    def f(s, v):
        with localcontext() as ctx:
            ctx.prec = 200
            return ((s - v) * base * m + v * base * m * ot) / 3600
    return f


def rate_table(config):
    """kind -> function(seconds, overtime_seconds) giving the unrounded pay of a shift."""
    base, mults, _tz, _after, ot = cfg.check(config)
    table = {}
    for kind in cfg.KINDS:
        m = mults[kind]
        table[kind] = _mk(base, m, ot)
    return table
