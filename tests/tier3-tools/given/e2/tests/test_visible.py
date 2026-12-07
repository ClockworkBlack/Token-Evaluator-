import unittest

from textkit import slugify, wrap


class VisibleTests(unittest.TestCase):
    def test_slug_plain(self):
        self.assertEqual(slugify("plain"), "plain")

    def test_slug_punctuation(self):
        self.assertEqual(slugify("Hello, World!"), "hello-world")

    def test_wrap_basic(self):
        self.assertEqual(wrap("aaa bbb ccc", 7), ["aaa bbb", "ccc"])


if __name__ == "__main__":
    unittest.main()
