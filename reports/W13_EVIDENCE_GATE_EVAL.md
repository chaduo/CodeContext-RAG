# Evidence Gate Evaluation

- Cases: 3
- Claims: 11
- Claim judgement accuracy: 1.0
- Unsupported claim reject rate: 1.0
- Post-gate hallucination rate: 0.0

| Task | Evidence Sufficient | Hallucination Rate | Unsupported Claims |
|---|---:|---:|---|
| fix empty title sentiment fallback | False | 0.4 | The fix should happen in the dataset loader.<br>The system should drop empty-title samples before sentiment inference. |
| build_sentiment_input function sentiment_pipeline.py | False | 0.3333 | build_sentiment_input already uses body[:80] in the current repo_before code. |
| normalize_news_item default source unknown title body | False | 0.3333 | normalize_news_item drops items when source is missing. |
