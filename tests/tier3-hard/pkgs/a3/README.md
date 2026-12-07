# stock reservation package

A store keeps `store.data`, a dict of `sku -> {"on_hand": int, "reserved": int}`. The units a customer
can still reserve are `on_hand - reserved` (the units available). Modules are flat files that import
each other by name.

## store.py
- `OutOfStock`: the exception raised when a reservation asks for more units than are available.
- `Store(data=None)`: builds a store from a dict of the shape above (`reserved` may be missing and then
  means 0). The store keeps its own copy of what it was given. If any `on_hand` or `reserved` is not
  an int that is at least 0, or any `reserved` is greater than its `on_hand`, raises ValueError.
- `Store.add_stock(sku, qty)`: adds `qty` to `on_hand`, creating the sku if needed. `qty` must be a
  positive int, otherwise ValueError and nothing changes.
- `Store.available(sku)`: `on_hand - reserved` of the sku.
- `Store.snapshot()`: an independent copy of the data. Later changes to the store, including changes to
  `reserved` counts, never change a snapshot.
- `Store.restore(snap)`: replaces the store's data with a copy of `snap`. The snapshot stays independent
  and can be restored again.

## txn.py
- `Transaction(store)`: a context manager. On enter it takes a snapshot of the store. When the block
  raises an exception it restores the snapshot and lets the exception propagate to the caller, whatever
  its type. When the block ends normally the changes stay. A Transaction object can be used again.
  Transactions may be nested: a failed inner block restores only the state at its own entry.

## orders.py
- `reserve(store, sku, qty)`: adds `qty` to the sku's `reserved` count. Raises `OutOfStock` if `qty` is
  greater than the units available (reserving exactly the available units is allowed). `qty` must be a
  positive int, otherwise ValueError. An unknown sku raises KeyError.
- `release(store, sku, qty)`: subtracts `qty` from `reserved`. `qty` must be a positive int, otherwise
  ValueError (checked before the sku, as in `reserve`); an unknown sku raises KeyError. Releasing more
  than is reserved raises ValueError and changes nothing.
- `place(store, lines)`: `lines` is a list of `(sku, qty)`. Reserves every line inside one Transaction,
  all or nothing: if any line fails, no line stays reserved and the exception propagates to the caller.
  Returns the total number of units reserved (0 for no lines).
- `cancel(store, lines)`: releases every line inside one Transaction, all or nothing, with the same
  rules as `release`. Returns the total number of units released.
- `transfer(store, src, dst, qty)`: moves `qty` units of `on_hand` from sku `src` to sku `dst`. The
  checks run in this order, and any failure changes nothing: `qty` must be a positive int, otherwise
  ValueError; an unknown `src` or `dst` raises KeyError (`src` first); `qty` greater than the units
  available of `src` raises `OutOfStock`.
- `spread(qty, parts)`: a list of `parts` ints that sum to `qty`, whose sizes differ by at most 1, the
  larger ones first (`spread(7, 3)` is `[3, 2, 2]`). `qty` must be an int that is at least 0 and
  `parts` a positive int, otherwise ValueError.

## report.py
- `shortfalls(store, lines)`: a dict of sku to the number of units missing for `lines`
  (the qty summed per sku, minus the units available), only for skus that are short. A sku the store
  does not know has 0 units available, so its whole quantity is short. It changes nothing.
- `low_stock(store, threshold)`: the sorted list of skus whose available units are at most `threshold`.
- `reserved_percent(store)`: a dict of sku to the whole percent of its `on_hand` that is reserved,
  with exact halves rounded up (1 reserved of 8 on hand is 13); 0 for a sku with `on_hand` 0.
