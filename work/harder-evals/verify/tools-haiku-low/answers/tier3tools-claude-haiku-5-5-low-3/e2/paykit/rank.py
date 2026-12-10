"""Ranking."""
from . import money
from .errors import require


def rank_earners(result, n=None):
    """Names by pay, highest first; equal pays by name (see README)."""
    require(isinstance(result, dict), "result must be a dict")
    items = [(money.D(v["pay"]), name) for name, v in result.items()]
    items.sort(key=lambda item: (-item[0], item[1]))
    names = [name for _pay, name in items]
    if n is None:
        return names
    require(isinstance(n, int) and not isinstance(n, bool) and n >= 0, "bad n %r" % (n,))
    return names[:n]
