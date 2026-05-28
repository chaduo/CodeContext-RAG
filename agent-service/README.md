# Agent Service

W3 最小服务化入口。

目标：

> 把脚本级代码检索封装成稳定 API，后续供 Mini Claude Code / Agent 在编辑前获取相关代码上下文。

当前版本先复用 `rag-baseline/baseline.py` 的本地 AST metadata 检索，不直接依赖 RAGFlow、Ollama 或外部 embedding 服务。

## Run

```powershell
cd 项目/agentic-rag/agent-service
conda activate fastapi-rag
uvicorn app.main:app --reload --port 8000
```

如果当前环境没有 FastAPI，再执行：

```powershell
pip install -r requirements.txt
```

## Smoke Test

```powershell
curl http://localhost:8000/health
```

```powershell
curl -X POST http://localhost:8000/retrieve `
  -H "Content-Type: application/json" `
  -d "{\"query\":\"memory.py 中 save_memory 函数负责什么？\",\"top_k\":3,\"use_ast\":true}"
```

## API

### `GET /health`

返回服务状态、文档数量和 chunk 数量。

### `POST /retrieve`

请求：

```json
{
  "query": "memory.py 中 save_memory 函数负责什么？",
  "top_k": 3,
  "use_ast": true
}
```

响应返回 top-k chunks，包括：

```text
file_path
symbol_name
symbol_type
start_line
end_line
score
content_preview
```
