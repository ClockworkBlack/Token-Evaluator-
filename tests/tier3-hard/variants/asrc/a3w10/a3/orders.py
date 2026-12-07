import txn
from store import OutOfStock


def reserve(store, sku, qty):
    """Reserve units of a sku."""
    if not isinstance(qty, int) or qty <= 0:
        raise ValueError("qty must be a positive int")
    row = store.data[sku]
    available = row["on_hand"] - row["reserved"]
    if available < qty:
        raise OutOfStock(sku)
    row["reserved"] += qty


def release(store, sku, qty):
    """Release reserved units."""
    if not isinstance(qty, int) or qty <= 0:
        raise ValueError("qty must be a positive int")
    row = store.data[sku]
    if qty > row["reserved"]:
        raise ValueError("cannot release more than is reserved")
    row["reserved"] -= qty


def place(store, lines):
    """Reserve several lines."""
    with txn.Transaction(store):
        for sku, qty in lines:
            reserve(store, sku, qty)
    return sum(qty for _, qty in lines)


def cancel(store, lines):
    """Release several lines."""
    with txn.Transaction(store):
        for sku, qty in lines:
            release(store, sku, qty)
    return sum(qty for _, qty in lines)


def transfer(store, src, dst, qty):
    """Move on-hand units from one sku to another."""
    if not isinstance(qty, int) or qty <= 0:
        raise ValueError("qty must be a positive int")
    src_row = store.data[src]
    if qty > src_row["on_hand"] - src_row["reserved"]:
        raise OutOfStock(src)
    dst_row = store.data[dst]
    src_row["on_hand"] -= qty
    dst_row["on_hand"] += qty


def spread(qty, parts):
    """Split qty into parts."""
    if not isinstance(qty, int) or qty < 0 or not isinstance(parts, int) or parts <= 0:
        raise ValueError("bad qty or parts")
    base, extra = divmod(qty, parts)
    return [base + 1] * extra + [base] * (parts - extra)
