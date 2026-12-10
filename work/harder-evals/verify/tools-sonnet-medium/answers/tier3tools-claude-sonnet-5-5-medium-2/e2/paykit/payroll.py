"""Payroll over many shifts."""
from . import clock, config as cfg, ledger, money, overtime, rates, shifts
from .errors import require


def payroll(shifts_in, config):
    """See README."""
    require(isinstance(shifts_in, list), "shifts must be a list")
    _base, _m, site, threshold, _ot = cfg.check(config)
    table = rates.rate_table(config)
    groups = {}
    for i, raw in enumerate(shifts_in):
        s = shifts.parse(raw, i)
        groups.setdefault(s.worker, []).append(s)
    result = {}
    for worker, items in groups.items():
        ordered = shifts.in_order(items)
        shifts.check_no_overlap(ordered)
        extra = overtime.split([s.seconds for s in ordered], threshold)
        acc = ledger.new_account(worker)
        for s, v in zip(ordered, extra):
            pay = money.round_cents(table[s.kind](s.seconds, v))
            day = clock.local_day(shifts_in[s.index]["start"], config["site_offset"])
            ledger.add(acc, s.seconds, pay, day, s.kind, v)
        result[worker] = ledger.as_result(acc)
    return result
