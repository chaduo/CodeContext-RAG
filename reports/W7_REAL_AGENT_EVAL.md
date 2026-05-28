# W7 Real Agent Eval: Mini Claude / Ollama

日期：2026-05-25

## 1. 目标

> 把 W6 的 `doc_rag_plus_ast` context pack 喂给真实本地模型或 Mini Claude，而不是只停留在 deterministic patch。

## 2. 已实现入口

### 2.1 生成 Context Pack

```powershell
python agent-lab/build_context_pack.py `
  --case eval-harness/cases/case_004_empty_title_sentiment `
  --mode doc_rag_plus_ast `
  --output reports/case_004_CONTEXT_PACK.md
```

### 2.2 Context Pack 离线指标

```powershell
python agent-lab/eval_context_pack.py --output reports/W6_CONTEXT_METRICS.json
```

指标：

```text
doc_recall:
  expected knowledge docs returned in top-k / expected docs

symbol_recall:
  expected code symbols returned in top-k / expected symbols

constraint_recall:
  expected historical constraints present in returned context / expected constraints

all_context_requirements_met:
  docs + symbols + constraints 是否全部命中
```

当前摘要：

```text
doc_rag_plus_ast:
  doc_recall_avg = 1.0
  symbol_recall_avg = 1.0
  constraint_recall_avg = 1.0
  all_context_requirements_met = 4/4
```

### 2.3 Ollama 原生接口评测

不依赖 `openai` / `anthropic` Python 包，直接调用 Ollama `/api/chat`：

```powershell
python agent-lab/run_ollama_context_eval.py `
  --case eval-harness/cases/case_004_empty_title_sentiment `
  --mode doc_rag_plus_ast `
  --base-url http://127.0.0.1:11434 `
  --model qwen2.5-coder:7b `
  --output reports/W7_OLLAMA_CONTEXT_EVAL.json
```

### 2.4 OpenAI-compatible 接口评测

不依赖 `openai` Python 包，直接调用 `/v1/chat/completions`：

```powershell
python agent-lab/run_openai_context_eval.py `
  --case eval-harness/cases/case_004_empty_title_sentiment `
  --mode doc_rag_plus_ast `
  --api-base http://127.0.0.1:11434/v1 `
  --api-key ollama `
  --model qwen2.5-coder:7b `
  --output reports/W7_OPENAI_CONTEXT_EVAL.json
```

### 2.5 Mini Claude CLI 评测

需要 Mini Claude 的 Python 依赖可用：

```powershell
python agent-lab/run_mini_claude_context_eval.py `
  --case eval-harness/cases/case_004_empty_title_sentiment `
  --mode doc_rag_plus_ast `
  --api-base http://127.0.0.1:11434/v1 `
  --api-key ollama `
  --model qwen2.5-coder:7b `
  --output reports/W7_MINI_CLAUDE_CONTEXT_EVAL.json
```

该 runner 会：

```text
1. 复制 repo_before 和 tests 到临时目录
2. 生成 context_pack.md
3. 在临时 repo 内启动 Mini Claude
4. 让 Mini Claude read/edit/run unittest
5. 再由 runner 独立运行 unittest
6. 记录 tests_ok、tool_call_count、tools_called、tokens_used
```

## 3. 当前真实模型连通性

用户提供配置：

```text
Base URL: http://127.0.0.1:11434
OpenAI-compatible Base URL: http://127.0.0.1:11434/v1
Model: qwen2.5-coder:7b
Embedding Model: bge-m3:latest
```

当前从本环境调用三种路径都失败：

```text
Ollama native direct:
  Remote end closed connection without response

OpenAI-compatible direct:
  Remote end closed connection without response

Mini Claude:
  Error: Connection error.
  tool_call_count = 0
  tokens_used = 0
```

这说明评测脚本和 Mini Claude 已进入模型调用阶段，但远端 Ollama 没有完成响应。优先排查：

```text
1. Ollama 是否设置 OLLAMA_HOST=0.0.0.0:11434
2. Windows 防火墙是否允许 11434 入站
3. 127.0.0.1 是否是当前可达的本地 Ollama 地址，或通过参数传入你的实际局域网 IP
4. 服务器上 curl http://127.0.0.1:11434/api/tags 是否正常
5. 客户端上 curl http://127.0.0.1:11434/api/tags 是否正常
```

## 4. 评测口径

真实 Agent 评测不只看最终输出，还看：

```text
tests_ok:
  修复后 unittest 是否通过

parse_ok:
  模型输出是否能解析为 patch JSON

guard_ok:
  AST Guard 是否接受写入

tool_call_count:
  Mini Claude 定位和修改过程中调用了多少工具

tokens_used:
  Mini Claude telemetry 记录的 token 用量

latency_ms:
  模型调用或 Mini Claude run 总耗时
```

## 5. 当前结论

> Context Pack 生成、离线指标、deterministic harness、Ollama direct runner、OpenAI-compatible runner、Mini Claude runner 和一键总评入口都已实现。`fastapi-rag` 环境中的 Mini Claude 依赖也已补齐。当前剩余阻塞不是代码功能，而是本环境无法成功访问用户提供的 Ollama 服务。

## 6. 一键总评

新增：

```text
agent-lab/run_full_eval.py
```

运行：

```powershell
conda run -n fastapi-rag python agent-lab/run_full_eval.py `
  --mini-claude-python D:/develop/Anaconda3/envs/fastapi-rag/python.exe `
  --api-base http://127.0.0.1:11434/v1 `
  --ollama-base-url http://127.0.0.1:11434 `
  --model qwen2.5-coder:7b
```

输出：

```text
reports/W7_FULL_EVAL.json
```
