# CodeContext-RAG

CodeContext-RAG is a local context retrieval system for private Coding Agent
workflows. It turns project documents, historical issues, experiment notes,
harness reports, Python AST symbols, and CodeGraph traces into structured
context assets that can be retrieved by Mini Claude Code before an edit task.

The project is designed for private lab repositories where code and notes should
stay local while still being searchable through RAGFlow and a lightweight
FastAPI context service.

## What Is Included

- `context-pipeline/`: KnowledgeAsset ingestion, SQLite storage, hybrid
  retrieval, Evidence Gate, RAGFlow sync, Redis cache, and FastAPI endpoints.
- `agent-lab/`: small Agentic RAG experiments, context pack generation, and
  Mini Claude integration scripts.
- `eval-harness/`: deterministic coding tasks and tests used to compare
  `no_rag`, `grep`, `hybrid`, and `codegraph` context strategies.
- `rag-baseline/`: early token/AST retrieval baseline.
- `docs/`: design notes, interview playbooks, RAGFlow hook notes, and learning
  guides.
- `reports/`: curated evaluation outputs and reproducible metric records.

Local generated assets such as SQLite databases, staged Markdown uploads,
`.codegraph` databases, caches, and `.env.local` are intentionally ignored.

## Quick Start

```powershell
cd 项目/agentic-rag
copy .env.example .env.local
```

Edit `.env.local` with your local RAGFlow and Ollama settings.

Run the context pipeline:

```powershell
cd context-pipeline
python scripts/ingest_all.py
python scripts/eval_retrieval.py
python -m unittest discover -s tests
```

Start the API:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8010
```

Useful endpoints:

- `GET /health`
- `POST /retrieve`
- `POST /context`
- `POST /query/plan`
- `POST /graph/trace`
- `GET /cache/status`
- `GET /metrics`

## RAGFlow Sync

RAGFlow credentials are read from environment variables:

```powershell
$env:RAGFLOW_BASE_URL = "http://localhost:9380"
$env:RAGFLOW_API_KEY = "..."
$env:RAGFLOW_DATASET_ID = "..."
```

Dry-run Markdown staging and upload planning:

```powershell
python scripts/sync_to_ragflow.py --dry-run
```

## Mini Claude Integration

`agent-lab/run_mini_claude_context_eval.py` can call the Context API and prepend
the returned Context Pack to Mini Claude tasks:

```powershell
cd ..
python agent-lab/run_mini_claude_context_eval.py `
  --case eval-harness/cases/case_004_empty_title_sentiment `
  --mode agentic_rag `
  --context-api-url http://127.0.0.1:8010 `
  --api-base http://127.0.0.1:11434/v1 `
  --api-key ollama `
  --model qwen2.5-coder:7b
```

## Evaluation

The repository keeps small deterministic harness cases so retrieval changes can
be compared without uploading private code:

```powershell
python agent-lab/run_suite.py --output reports/W5_SUITE_RESULT.json
python context-pipeline/scripts/eval_compare_retrievers.py
python context-pipeline/scripts/eval_evidence_gate.py
python context-pipeline/scripts/eval_repomap_metrics.py
```

Core metrics include:

- `doc_hit@K`
- `symbol_hit@K`
- `file_hit@K`
- `keyword_hit@K`
- `MRR`
- Evidence support rate
- Patch pass rate
- Estimated context tokens and tool calls

## GitHub Upload Notes

Commit source code, configs with placeholders, docs, tests, harness cases, and
curated reports. Do not commit:

- `.env`, `.env.local`, API keys, or LAN-only credentials
- `context-pipeline/data/assets/*.sqlite3`
- `context-pipeline/data/staging/`
- `.codegraph/`
- `__pycache__/`, `.pytest_cache/`, or local model/vector caches
