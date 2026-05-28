# Experiment Note: title fallback strategy

Project: news-public-opinion
Experiment: 2025-03-title-fallback

We compared three fallback strategies for empty news titles:

1. Drop the sample.
2. Use `"unknown"` for the sentiment model input.
3. Use the article body preview.

Result:

The best behavior was to use `body[:80]` after trimming whitespace. If both title and body are blank, use `"unknown"`.

This preserves sample count and avoids sending an empty string to the sentiment model.
