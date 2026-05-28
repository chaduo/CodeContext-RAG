import unittest

from sentiment_pipeline import build_sentiment_input


class BuildSentimentInputTest(unittest.TestCase):
    def test_uses_trimmed_title_when_present(self):
        item = {"title": "  Policy update  ", "body": "long body"}
        self.assertEqual(build_sentiment_input(item), "Policy update")

    def test_empty_title_falls_back_to_body_preview(self):
        body = "A" * 100
        item = {"title": "   ", "body": body}
        self.assertEqual(build_sentiment_input(item), "A" * 80)

    def test_missing_title_keeps_sample_with_body_preview(self):
        item = {"body": "Local incident report"}
        self.assertEqual(build_sentiment_input(item), "Local incident report")

    def test_blank_title_and_body_uses_unknown(self):
        item = {"title": "", "body": "   "}
        self.assertEqual(build_sentiment_input(item), "unknown")


if __name__ == "__main__":
    unittest.main()
