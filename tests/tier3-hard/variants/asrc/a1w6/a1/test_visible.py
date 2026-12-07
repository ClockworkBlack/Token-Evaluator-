import unittest

import invoice


class InvoiceTest(unittest.TestCase):
    def test_discount_applies_to_each_line(self):
        lines = [(1999, 20), (505, 20)]
        self.assertEqual(invoice.total(lines, 10), 2705)


if __name__ == "__main__":
    unittest.main()
