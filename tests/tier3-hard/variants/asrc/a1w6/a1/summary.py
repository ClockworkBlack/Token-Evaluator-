from decimal import Decimal

import invoice
import tax


def rate_key(rate_pct):
    """Text key of a rate."""
    return format(Decimal(str(rate_pct)).normalize(), "f")


def by_rate(lines, discount_pct=0):
    """Net and tax per rate."""
    groups = {}
    for cents, rate_pct in lines:
        net = invoice.discounted_net(cents, discount_pct)
        row = groups.setdefault(rate_key(rate_pct), [0, 0])
        row[0] += net
    for key, row in groups.items():
        row[1] = tax.line_tax(row[0], Decimal(key))
    return dict((key, tuple(row)) for key, row in groups.items())


def top_rate(lines, discount_pct=0):
    """Rate with the largest tax."""
    groups = by_rate(lines, discount_pct)
    if not groups:
        return None
    return max(groups, key=lambda key: (groups[key][1], Decimal(key)))
