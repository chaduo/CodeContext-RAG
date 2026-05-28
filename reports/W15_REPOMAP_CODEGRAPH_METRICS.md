# Repo-Map / CodeGraph Metrics

- Cases: 4
- Top K: 3

## Summary

- grep target_symbol_hit@3: 0.0%
- AST / Repo-Map target_symbol_hit@3: 100.0%
- Doc+AST target_symbol_hit@3: 100.0%
- Estimated first-round tool calls: 2.50 -> 1.00 (60.0% reduction)
- Code-only context tokens: 14.50 -> 13.75 (5.2% reduction)

Note: token reduction is not resume-worthy on the current tiny harness because source files are too small.

## Patch Pass Rate

| Mode | Tests Passed | Pass Rate |
|---|---:|---:|
| grep_agent | 2/4 | 50.0% |
| ast_rag | 3/4 | 75.0% |
| doc_rag_plus_ast | 4/4 | 100.0% |
| agentic_rag | 4/4 | 100.0% |

## Retrieval Top-5

| Mode | doc_hit@5 | symbol_hit@5 | file_hit@5 | keyword_hit@5 | MRR |
|---|---:|---:|---:|---:|---:|
| no_rag | 0.0% | 0.0% | 0.0% | 16.7% | 0.000 |
| grep | 91.7% | 100.0% | 100.0% | 91.7% | 0.642 |
| hybrid | 100.0% | 100.0% | 100.0% | 100.0% | 0.537 |
| codegraph | 100.0% | 100.0% | 100.0% | 100.0% | 0.604 |
