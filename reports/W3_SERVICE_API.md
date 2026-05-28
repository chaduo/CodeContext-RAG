# W3 Service API

日期：2026-05-25

## 1. 阶段目标

> 把代码检索从脚本和 RAGFlow UI 操作推进到可调用 API，方便后续接入 Mini Claude Code、记录 latency、做压测和监控。

## 2. 当前最小实现

新增目录：

```text
agent-service/
```

接口：

```text
GET  /health
POST /retrieve
```

当前 `/retrieve` 先复用 `rag-baseline/baseline.py` 的本地 AST metadata 检索，不直接依赖 RAGFlow/Ollama。

这个取舍是有意的：

> W3 Day 1 的重点是先固定服务接口和返回 schema，而不是继续被 embedding 服务稳定性拖住。后续可以把底层检索实现替换为 RAGFlow retrieval API 或混合检索。

## 3. 验收命令

```powershell
cd 项目/agentic-rag/agent-service
conda activate fastapi-rag
uvicorn app.main:app --reload --port 8000
```

```powershell
curl http://localhost:8000/health
```

```powershell
curl -X POST http://localhost:8000/retrieve `
  -H "Content-Type: application/json" `
  -d "{\"query\":\"memory.py 中 save_memory 函数负责什么？\",\"top_k\":3,\"use_ast\":true}"
```

## 4. 面试可讲点

> 我没有让检索能力停留在脚本或 RAGFlow UI 里，而是抽象成 `/retrieve` 服务接口。这样 Agent 不需要关心底层是 token chunk、AST metadata、RAGFlow hybrid retrieval 还是 reranker，只需要消费统一的 top-k context schema。

## 5. 本地验收结果

当前 conda 环境：

```text
fastapi-rag
Python 3.11.15
fastapi 0.136.1
uvicorn 0.46.0
pydantic 2.13.3
```

`/health` 结果：

```json
{
  "status": "ok",
  "docs": 6,
  "ast_chunks": 112,
  "token_chunks": 152
}
```

对比 query：

```text
Where is compress_messages in context_manager.py?
```

`use_ast=true`：

```text
Top1: context_manager.py::compress_messages
score: 0.3588
```

`use_ast=false`：

```text
Top1: agent.py::tokens(...)
Top3: context_manager.py::tokens(...)
```

结论：

> 服务化接口已经跑通，并且在同一个 query 下能看到 AST metadata 检索相对 token-only 检索的优势：AST 模式能直接返回函数级 symbol，token-only 只能返回普通文本片段。
