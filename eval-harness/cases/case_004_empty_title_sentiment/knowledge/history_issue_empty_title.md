# History Issue: empty title sentiment crash

Project: news-public-opinion
Module: sentiment
Status: active

Several crawled news items have an empty `title` field. A previous quick fix dropped these samples before sentiment inference, but that reduced recall for local incident monitoring.

Decision:

- Do not drop empty-title samples.
- Keep one sentiment input per news item.
- The fix should happen in the sentiment input builder, not in the dataset loader.
