# pricing

Small billing helpers. All money is in integer cents. Standard library only. The modules are `pricing/units.py`, `pricing/tiers.py`, `pricing/alloc.py` and `pricing/invoice.py`; each function below must behave as written.

## units.py

- `parse_cents(text)`: `"12.34"` gives `1234`. Accepts an optional leading `-`, digits, and an optional `.` with one or two digits. Anything else raises `ValueError`.
- `format_cents(c)`: the inverse, always with two decimals: `1234` gives `"12.34"`, `-5` gives `"-0.05"`.
- `div_round_half_up(n, d)`: the integer nearest to `n / d`, where an exact half rounds up. Defined for integers `n >= 0` and `d > 0`, of any size. `div_round_half_up(5, 2)` is `3`; `div_round_half_up(7, 3)` is `2`.

## tiers.py

- `tier_cost(units, tiers)`: graduated pricing. `tiers` is a list of `(upto, price)` pairs in ascending order of `upto`; the last pair has `upto` equal to `None` (no limit). Units 1 to `upto` of the first pair cost `price` cents each, the next units up to the second `upto` cost the second price, and so on. Only the units that fall in a tier are charged at that tier's price. `units` is an integer `>= 0`. Example: with tiers `[(100, 5), (None, 3)]`, 150 units cost `100*5 + 50*3 = 650`.

## alloc.py

- `allocate(total, weights)`: split `total` cents among the weights (integers `>= 0`, at least one `> 0`) in proportion to them. Each share is the exact proportion rounded down; the cents that are left over are then handed out one cent at a time to the shares with the largest fractional remainder, a tie going to the lower index. The shares always add up to `total`, and a weight of 0 always gets 0. `allocate(100, [1, 1, 1])` is `[34, 33, 33]`.

## invoice.py

- `build_invoice(units, tiers, tax_bp, discount_bp)`: `subtotal = tier_cost(units, tiers)`; `discount = div_round_half_up(subtotal * discount_bp, 10000)`; `tax = div_round_half_up((subtotal - discount) * tax_bp, 10000)`; `total = subtotal - discount + tax`. Returns a dict with the keys `subtotal`, `discount`, `tax`, `total`. `tax_bp` and `discount_bp` are basis points (1% is 100).
- `split_invoice(invoice, weights)`: `allocate(invoice["total"], weights)`.
- `render(invoice)`: four lines joined by `
` (no trailing newline), in the order Subtotal, Discount, Tax, Total. Each line is the label and a colon, padded with spaces to 10 characters, followed by the amount from `format_cents`. Example: `Tax:      1.40`.

## Tests

`cd e4 && python3 -m unittest tests.test_visible` runs the visible test. It is a sample only.
