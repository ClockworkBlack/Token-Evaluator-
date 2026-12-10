"""Ranking."""
from . import money
from .errors import require


def rank_earners(result, n=None):
    """Names by pay, highest first (see README)."""
    require(isinstance(result, dict), "result must be a dict")
    require(n is None or (isinstance(n, int) and not isinstance(n, bool) and n >= 0), "n must be an int >= 0")
    items = []
    for name, v in result.items():
        require(isinstance(v, dict) and "pay" in v, "bad result entry %r" % (name,))
        items.append((money.D(v["pay"]), name))
    items.sort(key=lambda item: (-item[0], item[1]))
    names = [name for _pay, name in items]
    return names if n is None else names[:n]
