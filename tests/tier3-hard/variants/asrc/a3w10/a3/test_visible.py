import unittest

import orders
import store


class ReserveTest(unittest.TestCase):
    def test_reserve_all_available_units(self):
        s = store.Store({"A": {"on_hand": 5, "reserved": 2}})
        orders.reserve(s, "A", 3)
        self.assertEqual(s.data["A"]["reserved"], 5)


if __name__ == "__main__":
    unittest.main()
