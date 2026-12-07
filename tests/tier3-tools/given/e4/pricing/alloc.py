"""Proportional allocation of cents."""


def allocate(total, weights):
    """Split total cents in proportion to weights (see README.md)."""
    whole = sum(weights)
    shares = [total * w // whole for w in weights]
    left = total - sum(shares)
    shares[-1] += left
    return shares


def allocate_capped(total, weights, caps):
    """Like allocate, but share i may not exceed caps[i] (see README.md)."""
    shares = allocate(total, weights)
    return [min(s, c) for s, c in zip(shares, caps)]
