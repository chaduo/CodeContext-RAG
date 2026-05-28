# Retrieval Comparison Report

- Eval cases: 12
- Top K: 5

| Mode | doc_hit@5 | symbol_hit@5 | file_hit@5 | keyword_hit@5 | MRR | Avg Latency ms |
|---|---:|---:|---:|---:|---:|---:|
| no_rag | 0.000 | 0.000 | 0.000 | 0.167 | 0.000 | 0.00 |
| grep | 0.917 | 1.000 | 1.000 | 0.917 | 0.642 | 8.21 |
| hybrid | 0.917 | 1.000 | 1.000 | 0.917 | 0.439 | 160.11 |
