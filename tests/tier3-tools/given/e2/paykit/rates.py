"""Pay rates per kind of shift."""
from . import config as cfg


def rate_table(config):
    """kind -> function(seconds, overtime_seconds) giving the unrounded pay of a shift."""
    base, mults, _tz, _after, ot = cfg.check(config)
    table = {}
    for kind in cfg.KINDS:
        m = mults[kind]
        table[kind] = lambda s, v: ((s - v) * base * m + v * base * m * ot) / 3600
    return table
