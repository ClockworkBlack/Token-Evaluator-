def shortfalls(store, lines):
    """Units missing per sku."""
    wanted = {}
    for sku, qty in lines:
        wanted[sku] = wanted.get(sku, 0) + qty
    missing = {}
    for sku, qty in wanted.items():
        gap = qty - (store.available(sku) if sku in store.data else 0)
        if gap > 0:
            missing[sku] = gap
    return missing


def low_stock(store, threshold):
    """Skus that are nearly sold out."""
    return sorted(sku for sku in store.data if store.available(sku) <= threshold)


def reserved_percent(store):
    """Percent of stock reserved per sku."""
    return {sku: (row["reserved"] * 200 + row["on_hand"]) // (2 * row["on_hand"]) if row["on_hand"] else 0
            for sku, row in store.data.items()}
