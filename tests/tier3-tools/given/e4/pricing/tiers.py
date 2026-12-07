"""Graduated tier pricing."""


def tier_cost(units, tiers):
    """Cost in cents of `units` units under graduated `tiers` (see README.md)."""
    total = 0
    prev = 1
    for upto, price in tiers:
        top = units if upto is None else min(units, upto)
        if top > prev:
            total += (top - prev) * price
        if upto is None or units <= upto:
            break
        prev = upto
    return total
