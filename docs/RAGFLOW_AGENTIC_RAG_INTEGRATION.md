# RAGFlow Agentic RAG Integration

This project uses RAGFlow as the document knowledge backend and keeps AST/code
retrieval in the local Agent Context Layer.

## Role Split

RAGFlow is responsible for:

- document upload and parsing
- chunk generation
- embedding and index search
- metadata filtering
- knowledge document retrieval

The Agent Context Layer is responsible for:

- query planning for coding tasks
- combining RAGFlow document evidence with AST symbol context
- Evidence Gate checks before the coding agent edits files
- fallback to local manifest data during offline evaluation

## Environment Variables

Set these variables before running context evaluation or Mini Claude evaluation:

```powershell
$env:RAGFLOW_BASE_URL = "http://localhost:9380"
$env:RAGFLOW_API_KEY = "<your-ragflow-api-key>"
$env:RAGFLOW_DATASET_IDS = "<dataset-id>"
```

Optional tuning:

```powershell
$env:RAGFLOW_TOP_K = "8"
$env:RAGFLOW_SIMILARITY_THRESHOLD = "0.0"
$env:RAGFLOW_VECTOR_WEIGHT = "0.3"
$env:RAGFLOW_KEYWORD = "0"
$env:RAGFLOW_USE_KG = "0"
$env:RAGFLOW_TIMEOUT = "30"
```

Use strict mode only when debugging RAGFlow connectivity:

```powershell
$env:RAGFLOW_STRICT = "1"
```

Without strict mode, retrieval automatically falls back to local
`knowledge/manifest.json` so offline harness tests remain reproducible.

## Smoke Test

```powershell
cd 项目/agentic-rag
python agent-lab/ragflow_client.py "empty title sentiment fallback" --top-k 3
```

## Integrated Evaluation

After the variables are set, the existing modes automatically use RAGFlow for
document retrieval:

```powershell
python agent-lab/build_context_pack.py `
  --case eval-harness/cases/case_004_empty_title_sentiment `
  --mode agentic_rag `
  --output reports/W10_RAGFLOW_AGENTIC_CONTEXT_PACK.md

python agent-lab/eval_context_pack.py `
  --modes agentic_rag doc_rag doc_rag_plus_ast `
  --output reports/W10_RAGFLOW_CONTEXT_METRICS.json
```

The expected flow is:

```text
user task
  -> Query Plan
  -> RAGFlow document retrieval
  -> AST symbol retrieval
  -> Evidence Gate
  -> Mini Claude context pack
```
