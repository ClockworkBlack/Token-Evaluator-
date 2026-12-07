from decimal import Decimal

import money
import tax


def discounted_net(cents, discount_pct):
    """Amount of one line after the discount."""
    return money.round_half_away(Decimal(cents) * (100 - Decimal(discount_pct)) / 100)


def breakdown(lines, discount_pct=0):
    """Net and tax of every line."""
    rows = []
    for cents, rate_pct in lines:
        net = discounted_net(cents, discount_pct)
        rows.append((net, tax.line_tax(net, rate_pct)))
    return rows


def total(lines, discount_pct=0):
    """Invoice total in cents."""
    gross = 0
    for cents, rate_pct in lines:
        gross += cents + tax.line_tax(cents, rate_pct)
    return gross * (100 - discount_pct) // 100


def round_total(cents, step):
    """Round a total to a multiple of step."""
    return round(cents / step) * step
