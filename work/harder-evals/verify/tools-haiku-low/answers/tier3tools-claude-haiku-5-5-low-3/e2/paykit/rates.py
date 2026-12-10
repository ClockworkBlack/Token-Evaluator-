"""Pay rates per kind of shift."""
from fractions import Fraction

from . import config as cfg


def _pay_function(rate, overtime_multiplier):
    def pay(seconds, overtime_seconds):
        return ((seconds - overtime_seconds) * rate + overtime_seconds * rate * overtime_multiplier) / 3600
    return pay


def rate_table(config):
    """kind -> function(seconds, overtime_seconds) giving the exact (unrounded) pay of a shift."""
    base, mults, _tz, _after, ot = cfg.check(config)
    ot_f = Fraction(ot)
    table = {}
    for kind in cfg.KINDS:
        table[kind] = _pay_function(Fraction(base) * Fraction(mults[kind]), ot_f)
    return table
