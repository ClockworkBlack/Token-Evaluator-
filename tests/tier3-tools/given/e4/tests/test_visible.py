import unittest

from pricing import alloc, tiers, units


class VisibleTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(units.parse_cents("12.34"), 1234)

    def test_alloc_exact(self):
        self.assertEqual(alloc.allocate(10, [1, 1]), [5, 5])

    def test_tier_boundary(self):
        self.assertEqual(tiers.tier_cost(100, [(100, 5), (None, 3)]), 500)


if __name__ == "__main__":
    unittest.main()
