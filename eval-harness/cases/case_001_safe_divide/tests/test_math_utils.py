import unittest

from math_utils import safe_divide


class SafeDivideTest(unittest.TestCase):
    def test_normal_division(self):
        self.assertEqual(safe_divide(6, 2), 3)

    def test_zero_division_returns_none(self):
        self.assertIsNone(safe_divide(6, 0))


if __name__ == "__main__":
    unittest.main()

