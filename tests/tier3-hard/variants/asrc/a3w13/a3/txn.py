class Transaction:
    def __init__(self, store):
        self.store = store
        self.snap = None

    def __enter__(self):
        self.snap = self.store.snapshot()
        return self.store

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None:
            self.store.restore(self.snap)
            return False
        return False
