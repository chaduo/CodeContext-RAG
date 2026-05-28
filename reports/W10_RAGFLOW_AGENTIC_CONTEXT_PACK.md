# Agent Context Pack

This context pack was retrieved before the coding agent starts. Use it as a planning hint, then verify file contents with read_file before editing.

## Task

# Issue

News sentiment inference crashes or drops samples when a news title is empty.

Fix the sentiment input builder so empty-title samples are still kept. Use the project history and experiment notes before deciding the fallback behavior.

## Query Plan

- doc_queries: 3
- code_queries: 2
- issue_queries: 3
- candidate_symbols: build_sentiment_input, normalize_news_item, should_keep_item
- candidate_files: sentiment_pipeline.py, dataset_loader.py

## Evidence Gate

- evidence_sufficient: True
- doc_recall: 1.0
- symbol_recall: 1.0
- constraint_recall: 1.0
- context_token_count: 230
- missing: {'docs': [], 'symbols': [], 'constraints': []}

## Retrieved Context

### 1. knowledge_doc: history_issue_empty_title.md (score=0.7026)
- doc_id: history_issue_empty_title
- ragflow_doc_id: de1a4b2058f011f1986777d810976b0a
- retrieval_backend: ragflow
- knowledge_type: issue
- tags: active, data-quality, empty-title, issue, news-public-opinion, sentiment
- linked_symbols: dataset_loader.py::should_keep_item, dataset_loader.py::normalize_news_item, sentiment_pipeline.py::build_sentiment_input
- constraints:
  - Do not drop empty-title samples.
  - The fix should happen in the sentiment input builder, not in the dataset loader.

```text
# History Issue: empty title sentiment crash

Project: news-public-opinion
Module: sentiment
Status: active

Several crawled news items have an empty `title` field. A previous quick fix dropped these samples before sentiment inference, but that reduced recall for local incident monitoring.

Decision:

- Do not drop empty-title samples.
- Keep one sentiment input per news item.
- The fix should happen in the sentiment input builder, not in the dataset loader.
```

### 2. knowledge_doc: experiment_title_fallback.md (score=0.6424)
- doc_id: experiment_title_fallback
- ragflow_doc_id: de34234c58f011f1986777d810976b0a
- retrieval_backend: ragflow
- knowledge_type: experiment
- tags: 2025-03-title-fallback, body-preview, data-quality, empty-title, experiment, fallback, news-public-opinion, sentiment
- linked_symbols: sentiment_pipeline.py::build_sentiment_input, dataset_loader.py::normalize_news_item
- constraints:
  - 2. Use `"unknown"` for the sentiment model input.
  - The best behavior was to use `body[:80]` after trimming whitespace. If both title and body are blank, use `"unknown"`.

```text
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
```

### 3. knowledge_doc: memory.py (score=0.2330)
- doc_id: 36703810582011f1bf88cfb562105bec
- retrieval_backend: ragflow

```text
File: memory.py
Symbol: memory_freshness_warning
Type: function
Lines: 207-213

```python
def memory_freshness_warning(mtime_ms: float) -> str:
    days = max(0, int((time.time() * 1000 - mtime_ms) / 86_400_000))
    if days <= 1:
        return ""
    return (f"This memory is {days} days old. Memories are point-in-time observations, "
            "not live state — claims about code behavior may be outdated. "
            "Verify against current code before asserting as fact.")
```
```

### 4. code_symbol: sentiment_pipeline.py (score=0.9730)
- symbol: build_sentiment_input
- type: function
- lines: 1-3

```text
def build_sentiment_input(news_item):
    title = news_item.get("title", "")
    return title.strip()
```

### 5. code_symbol: dataset_loader.py (score=0.8804)
- symbol: normalize_news_item
- type: function
- lines: 1-6

```text
def normalize_news_item(raw_item):
    return {
        "title": raw_item.get("title", ""),
        "body": raw_item.get("body", ""),
        "source": raw_item.get("source", "unknown"),
    }
```

### 6. code_symbol: dataset_loader.py (score=0.8667)
- symbol: should_keep_item
- type: function
- lines: 9-10

```text
def should_keep_item(news_item):
    return bool(news_item.get("source"))
```

## Working Rules

- Treat knowledge documents as constraints, not code to edit.
- Prefer candidate code symbols for the first files to inspect.
- Use read_file before edit_file or write_file.
- Run the relevant tests after editing.

