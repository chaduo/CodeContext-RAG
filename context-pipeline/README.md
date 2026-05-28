# Project Context Asset Pipeline

This MVP turns local project knowledge into structured context assets:

- local notes, issues, experiment docs
- Python AST code symbols
- Agent/harness JSON reports

Assets are stored in SQLite and can be retrieved through function calls or a
FastAPI app when `fastapi` is installed.

## Run

```powershell
cd 项目/agentic-rag/context-pipeline
python scripts/ingest_all.py
python scripts/eval_retrieval.py
python -m unittest discover -s tests
```

Dry-run RAGFlow staging:

```powershell
python scripts/sync_to_ragflow.py --dry-run
```

Start API after installing FastAPI:

```powershell
conda activate fastapi-rag
uvicorn app.main:app --host 127.0.0.1 --port 8010
```

Endpoints:

- `GET /health`
- `POST /retrieve`
- `POST /context`
- `GET /cache/status`
- `DELETE /cache?namespace=context`
- `GET /metrics`

## Optional Redis Cache

Redis is optional. If `redis` or the Redis service is unavailable, the API
falls back to the uncached path automatically.

Install the Python client in the FastAPI env:

```powershell
D:\develop\Anaconda3\envs\fastapi-rag\python.exe -m pip install redis
```

Start a dedicated local Redis for this project:

```powershell
docker run -d --name agentic-rag-redis -p 6389:6379 valkey/valkey:8
$env:REDIS_URL = "redis://127.0.0.1:6389/0"
```

If you want to reuse a password-protected Redis, set the password in the URL:

```powershell
$env:REDIS_URL = "redis://:YOUR_PASSWORD@127.0.0.1:6379/0"
```

Useful cache env vars:

```powershell
$env:CONTEXT_CACHE_ENABLED = "1"
$env:CONTEXT_CACHE_PREFIX = "context-pipeline"
$env:CONTEXT_CACHE_TTL_SECONDS = "300"
$env:CONTEXT_RESPONSE_CACHE_TTL_SECONDS = "300"
$env:RAGFLOW_CACHE_TTL_SECONDS = "300"
$env:CODEGRAPH_CACHE_TTL_SECONDS = "300"
```

Smoke test:

```powershell
python scripts/cache_smoke.py --redis-url redis://127.0.0.1:6389/0 --clear
python scripts/cache_smoke.py --redis-url redis://127.0.0.1:6389/0 --context
curl.exe http://127.0.0.1:8010/cache/status
```

The expected behavior is `first_hit: False`, then `second_hit: True`.

## Smoke Test

```powershell
curl.exe http://127.0.0.1:8010/health

curl.exe -X POST http://127.0.0.1:8010/retrieve `
  -H "Content-Type: application/json" `
  -d "{\"query\":\"empty title sentiment fallback\",\"top_k\":3}"

curl.exe -X POST http://127.0.0.1:8010/context `
  -H "Content-Type: application/json" `
  -d "{\"task\":\"fix empty title sentiment fallback\",\"budget_tokens\":1000}"
```

## Mini Claude Integration

`agent-lab/run_mini_claude_context_eval.py` can now read context from this API:

```powershell
cd ../
conda run -n fastapi-rag python agent-lab/run_mini_claude_context_eval.py `
  --case eval-harness/cases/case_004_empty_title_sentiment `
  --mode agentic_rag `
  --context-api-url http://127.0.0.1:8010 `
  --api-base http://127.0.0.1:11434/v1 `
  --api-key ollama `
  --model qwen2.5-coder:7b
```

If the API is unavailable, the Mini Claude eval script falls back to the
existing markdown context pack.
