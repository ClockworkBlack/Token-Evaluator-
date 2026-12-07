import invoice
import money


def _row(label, net, tax_amount):
    return "%-6s %12s %12s %12s" % (
        label,
        money.format_cents(net),
        money.format_cents(tax_amount),
        money.format_cents(net + tax_amount),
    )


def render(lines, discount_pct=0):
    """Render a text invoice."""
    rows = invoice.breakdown(lines, discount_pct)
    out = ["%-6s %12s %12s %12s" % ("LINE", "NET", "TAX", "TOTAL")]
    for i, (net, tax_amount) in enumerate(rows, 1):
        out.append(_row(str(i), net, tax_amount))
    out.append(_row("TOTAL", sum(n for n, _ in rows), sum(t for _, t in rows)))
    return "\n".join(out)


def csv(lines, discount_pct=0):
    """Render the invoice as CSV."""
    out = ["line,net,tax,total"]
    for i, (net, tax_amount) in enumerate(invoice.breakdown(lines, discount_pct), 1):
        out.append("%d,%s,%s,%s" % (i, money.format_cents(net), money.format_cents(tax_amount),
                                    money.format_cents(net + tax_amount)))
    return "\n".join(out)
