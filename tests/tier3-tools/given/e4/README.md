# pricing

Small billing helpers. All money is in integer cents. Standard library only. The modules are `pricing/units.py`, `pricing/tiers.py`, `pricing/alloc.py` and `pricing/invoice.py`; each function below must behave as written. `ValueError` is the only exception type the functions raise for bad input.

## units.py

- `parse_cents(text)`: `"12.34"` gives `1234`. Surrounding whitespace (as `str.strip` sees it) is ignored. What remains is an optional leading `-`, one or more ASCII digits `0`-`9` (no other Unicode digits), and an optional `.` followed by one or two ASCII digits. Anything else raises `ValueError` (for example `"+5"`, `".5"`, `"5."`, `"1,5"`, `"1e3"`, `""`). `"-0.5"` gives `-50`.
- `format_cents(c)`: the inverse, always with two decimals: `1234` gives `"12.34"`, `-5` gives `"-0.05"`.
- `div_round_half_up(n, d)`: the integer nearest to `n / d`, where an exact half rounds up. Defined for integers `n >= 0` and `d > 0`, of any size (no floating point). `div_round_half_up(5, 2)` is `3`; `div_round_half_up(7, 3)` is `2`.

## tiers.py

- `tier_cost(units, tiers, scale=1)`: graduated pricing. `tiers` is a list of `(upto, price)` pairs in strictly ascending order of `upto`; the last pair has `upto` equal to `None` (no limit) and no other pair does. Units 1 to `upto` of the first pair cost `price` each, the next units up to the second `upto` cost the second price, and so on. Only the units that fall in a tier are charged at that tier's price. `units` is an integer `>= 0`. Prices are in units of `1/scale` cent (`scale` is an integer `>= 1`): the cost is the sum over the tiers of `units in the tier * price`, and that one sum is divided by `scale` and rounded with `div_round_half_up` once, at the end (not tier by tier). The result is in cents. Example: with tiers `[(100, 5), (None, 3)]`, 150 units cost `100*5 + 50*3 = 650`. With `scale=1000` and tiers `[(None, 2500)]`, 3 units cost `div_round_half_up(7500, 1000) = 8`. The tiers are validated on every call, even when `units` is 0: an empty list, an `upto` that is not larger than the one before it (the first must be at least 1), a `None` anywhere but last, or a last `upto` that is not `None` raises `ValueError`; so do negative `units` and `scale < 1`.

## alloc.py

- `allocate(total, weights)`: split `total` cents among the weights (integers `>= 0`, at least one `> 0`; otherwise `ValueError`) in proportion to them. Each share is the exact proportion rounded down; the cents that are left over are then handed out one cent at a time to the shares with the largest fractional remainder, a tie going to the lower index. The shares always add up to `total`, and a weight of 0 always gets 0. `allocate(100, [1, 1, 1])` is `[34, 33, 33]`. A negative `total` (a credit) is allocated as `-total` and every share is negated: `allocate(-100, [1, 1, 1])` is `[-34, -33, -33]`.
- `allocate_capped(total, weights, caps)`: like `allocate`, but share `i` may not exceed `caps[i]` (integers `>= 0`, one per weight; a different length, a negative cap or a negative `total` raises `ValueError`). Work in rounds. Let `active` be the indexes with a positive weight and `remaining` be `total`. Each round: compute `allocate(remaining, [weights[i] for i in active])`. If no share is above its cap, those shares are final. Otherwise every active index whose share is above its cap is fixed at its cap, `remaining` drops by the sum of those caps, those indexes leave `active`, and the next round starts. Indexes with weight 0 get 0. If `total` is larger than the sum of the caps of the indexes with a positive weight, raise `ValueError`. Example: `allocate_capped(100, [1, 1, 2], [10, 100, 100])` is `[10, 30, 60]`.

## invoice.py

- `build_invoice(units, tiers, tax_bp, discount_bp, scale=1)`: `subtotal = tier_cost(units, tiers, scale)`; `discount = div_round_half_up(subtotal * discount_bp, 10000)`; `tax = div_round_half_up((subtotal - discount) * tax_bp, 10000)`; `total = subtotal - discount + tax`. Returns a dict with the keys `subtotal`, `discount`, `tax`, `total`. `tax_bp` and `discount_bp` are basis points (1% is 100): integers with `tax_bp >= 0` and `0 <= discount_bp <= 10000`, otherwise `ValueError`.
- `split_invoice(invoice, weights, caps=None)`: `allocate(invoice["total"], weights)` when `caps` is `None`, else `allocate_capped(invoice["total"], weights, caps)`.
- `render(invoice)`: four lines joined by `\n` (no trailing newline), in the order Subtotal, Discount, Tax, Total. Each line is the label and a colon, padded with spaces to 10 characters, followed by the amount from `format_cents`. Example: `Tax:      1.40`.

## Tests

`cd e4 && python3 -m unittest tests.test_visible` runs the visible test. It is a sample only.
