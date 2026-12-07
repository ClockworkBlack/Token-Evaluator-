# invoice package

All amounts are integer cents. A line is a pair `(cents, rate_pct)`; `cents` may be negative
(a credit note). `rate_pct` and `discount_pct` are percentages given as int or Decimal, never float.
Modules are flat files that import each other by name (`import money`).

## money.py
- `to_cents(text)`: parse a plain decimal string with at most two decimals into integer cents
  ("12.5" gives 1250, "-3.07" gives -307). Anything else raises ValueError.
- `round_half_away(x)`: round a Decimal to an int. Exact halves go away from zero
  (2.5 gives 3, -2.5 gives -3).
- `format_cents(cents)`: text with thousands commas and two decimals ("-1,234.56" for -123456).

## tax.py
- `rate_for(category)`: the percent rate of a category name in `RATES`; an unknown name raises ValueError.
- `line_tax(cents, rate_pct)`: the tax on one line in cents, rounded with `money.round_half_away`.
  Exact halves go away from zero, for negative lines too.
- `tax_for_category(cents, category)`: `line_tax` at the category's rate.
- `describe(cents, rate_pct)`: the text `<line_tax formatted with money.format_cents> at <rate_pct>%`, for example `0.03 at 1%`.

## invoice.py
- `discounted_net(cents, discount_pct)`: the line's amount after the discount, rounded with
  `money.round_half_away`. A negative line (a credit note) is never discounted: its discounted net
  is `cents` unchanged.
- `breakdown(lines, discount_pct=0)`: a list of `(net, tax)` per line, in order. `net` is the
  discounted net; `tax` is the tax on that discounted net.
- `total(lines, discount_pct=0)`: the discount applies to each line's net amount before tax, and each
  discounted net is rounded with `money.round_half_away` (credit notes are not discounted, see
  `discounted_net`). Tax is computed per line on the discounted net. The total is the sum over lines of (discounted net + tax). An empty list gives 0.

## report.py
- `render(lines, discount_pct=0)`: a text invoice, one row per line (position, net, tax, line total,
  each formatted with `money.format_cents`) followed by a `TOTAL` row. The `TOTAL` row equals
  `invoice.total(lines, discount_pct)`.

## summary.py
- `rate_key(rate_pct)`: the rate as text with no trailing zeros and no exponent: `5` for `5`,
  `Decimal("5.0")` and `Decimal("5.00")`, `8.25` for `Decimal("8.250")`, `20` for `Decimal("20")`.
- `by_rate(lines, discount_pct=0)`: a dict from `rate_key` of the line's rate to `(net, tax)`. Lines
  whose rates are equal as numbers share one entry. `net` is the sum of the lines' discounted nets
  (`invoice.discounted_net`); `tax` is the sum of the lines' individual taxes (`tax.line_tax` on each
  discounted net, rounded line by line), not the tax of the summed net. An empty list gives `{}`.
