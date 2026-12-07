from decimal import Decimal

import money

RATES = {
    "standard": Decimal("20"),
    "reduced": Decimal("5"),
    "zero": Decimal("0"),
}


def rate_for(category):
    """Look up the percent rate of a category."""
    try:
        return RATES[category.strip().lower()]
    except KeyError:
        raise ValueError("unknown category: %s" % category)


def line_tax(cents, rate_pct):
    """Tax on one line."""
    return money.round_half_away(Decimal(cents) * Decimal(rate_pct) / 100)


def tax_for_category(cents, category):
    """Tax on one line at a category rate."""
    return line_tax(cents, rate_for(category))


def describe(cents, rate_pct):
    """One-line description of a line's tax."""
    return "%s at %s%%" % (money.format_cents(line_tax(cents, rate_pct)), rate_pct)
