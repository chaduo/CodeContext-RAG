import unittest

from user_utils import normalize_username


class NormalizeUsernameTest(unittest.TestCase):
    def test_trim_and_lowercase(self):
        self.assertEqual(normalize_username("  Alice  "), "alice")

    def test_empty_becomes_anonymous(self):
        self.assertEqual(normalize_username("   "), "anonymous")


if __name__ == "__main__":
    unittest.main()

