"""Config checks."""
from . import clock, money
from .errors import require

KINDS = ("regular", "night", "weekend", "holiday")


def check(config):
    """Validate a config and return (base rate, multipliers, site tz, overtime seconds, overtime multiplier)."""
    require(isinstance(config, dict), "config must be a dict")
    for key in ("base_rate", "multipliers", "site_offset", "overtime_after", "overtime_multiplier"):
        require(key in config, "config needs %s" % key)
    mults = config["multipliers"]
    require(isinstance(mults, dict) and all(k in mults for k in KINDS), "multipliers for every kind")
    after = config["overtime_after"]
    require(isinstance(after, int) and not isinstance(after, bool) and after >= 0, "overtime_after")
    base = money.D(config["base_rate"])
    table = dict((k, money.D(mults[k])) for k in KINDS)
    return base, table, clock.parse_offset(config["site_offset"]), after * 3600, money.D(config["overtime_multiplier"])
