"""Invoice arithmetic built on the other modules."""
from . import alloc, tiers, units


def build_invoice(units_used, tier_table, tax_bp, discount_bp):
    """Return subtotal, discount, tax and total in cents (see README.md)."""
    subtotal = tiers.tier_cost(units_used, tier_table)
    discount = units.div_round_half_up(subtotal * discount_bp, 10000)
    tax = units.div_round_half_up((subtotal - discount) * tax_bp, 10000)
    return {"subtotal": subtotal, "discount": discount, "tax": tax,
            "total": subtotal - discount + tax}


def split_invoice(invoice, weights):
    """Split the invoice total among weights."""
    return alloc.allocate(invoice["total"], weights)


def render(invoice):
    """Four-line text of an invoice."""
    rows = [("Subtotal", "subtotal"), ("Discount", "discount"), ("Tax", "tax"), ("Total", "total")]
    return "\n".join("%-10s%s" % (label + ":", units.format_cents(invoice[key])) for label, key in rows)
