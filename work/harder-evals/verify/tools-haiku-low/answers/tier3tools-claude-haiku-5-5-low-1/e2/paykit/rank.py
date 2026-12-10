"""Ranking."""
from . import money
from .errors import require


def rank_earners(result, n=None):
    """Names by pay, highest first (see README)."""
    require(isinstance(result, dict), "result must be a dict")
    if n is not None:
        require(isinstance(n, int) and not isinstance(n, bool) and n >= 0, "n must be an int >= 0")
    items = [(money.D(v["pay"]), name) for name, v in result.items()]
    items.sort(key=lambda item: (-item[0], item[1]))
    names = [name for _pay, name in items]
    return names if n is None else names[:n]
