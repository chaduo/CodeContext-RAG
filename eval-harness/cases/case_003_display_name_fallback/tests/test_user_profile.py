import unittest

from user_profile import prepare_display_name


class PrepareDisplayNameTest(unittest.TestCase):
    def test_trims_existing_nickname(self):
        self.assertEqual(prepare_display_name({"nickname": "  Alice  "}), "Alice")

    def test_blank_nickname_uses_guest(self):
        self.assertEqual(prepare_display_name({"nickname": "   "}), "Guest")

    def test_missing_nickname_uses_guest(self):
        self.assertEqual(prepare_display_name({}), "Guest")


if __name__ == "__main__":
    unittest.main()
