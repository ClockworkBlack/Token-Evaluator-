class OutOfStock(Exception):
    """Raised when a reservation cannot be met."""


class Store:
    def __init__(self, data=None):
        self.data = {}
        for sku, row in (data or {}).items():
            on_hand, reserved = row["on_hand"], row.get("reserved", 0)
            for v in (on_hand, reserved):
                if not isinstance(v, int) or isinstance(v, bool) or v < 0:
                    raise ValueError("counts must be ints that are at least 0")
            if reserved > on_hand:
                raise ValueError("reserved exceeds on_hand")
            self.data[sku] = {"on_hand": on_hand, "reserved": reserved}

    def add_stock(self, sku, qty):
        """Add units on hand."""
        if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
            raise ValueError("qty must be a positive int")
        row = self.data.setdefault(sku, {"on_hand": 0, "reserved": 0})
        row["on_hand"] += qty

    def available(self, sku):
        """Units still free."""
        row = self.data[sku]
        return row["on_hand"] - row["reserved"]

    def snapshot(self):
        """Copy the data."""
        return {sku: dict(row) for sku, row in self.data.items()}

    def restore(self, snap):
        """Put a copy back."""
        self.data = {sku: dict(row) for sku, row in snap.items()}
