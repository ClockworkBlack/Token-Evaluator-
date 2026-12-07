"""Proportional allocation of cents."""


def allocate(total, weights):
    """Split total cents in proportion to weights (see README.md)."""
    whole = sum(weights)
    shares = [total * w // whole for w in weights]
    left = total - sum(shares)
    shares[-1] += left
    return shares
