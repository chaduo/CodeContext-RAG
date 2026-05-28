# Agent Lab

W4/W5 最小闭环实验：

```text
coding task
  -> retrieve context
  -> generate patch
  -> AST Guard
  -> lightweight harness
  -> test result
```

当前版本先用 deterministic patch 模拟 Agent 输出，目的是验证工程链路：

- `no_rag`: 不使用检索上下文，模拟 Agent 没有足够上下文时不修改。
- `grep_agent`: 模拟 Mini Claude Code 这类能 grep / 读文件的 Agent，不预注入 RAG 上下文。
- `token_rag`: 使用 token chunk 上下文，故意生成坏语法 patch，用于验证 AST Guard。
- `ast_rag`: 使用 AST metadata 上下文，生成正确 patch，通过 harness。
- `doc_rag`: 只检索历史 issue / 实验记录等知识文档，不提供代码 symbol。
- `doc_rag_plus_ast`: 同时检索知识文档和 AST symbol，生成 context pack。

后续可以把 `generate_patch()` 替换成 Mini Claude Code / LLM 调用。

## Run

```powershell
conda activate fastapi-rag
cd 项目/agentic-rag
python agent-lab/run_agent_task.py --case eval-harness/cases/case_001_safe_divide --mode ast_rag
```

对比三种模式：

```powershell
python agent-lab/run_agent_task.py --case eval-harness/cases/case_001_safe_divide --mode no_rag
python agent-lab/run_agent_task.py --case eval-harness/cases/case_001_safe_divide --mode grep_agent
python agent-lab/run_agent_task.py --case eval-harness/cases/case_001_safe_divide --mode token_rag
python agent-lab/run_agent_task.py --case eval-harness/cases/case_001_safe_divide --mode ast_rag
python agent-lab/run_agent_task.py --case eval-harness/cases/case_004_empty_title_sentiment --mode doc_rag
python agent-lab/run_agent_task.py --case eval-harness/cases/case_004_empty_title_sentiment --mode doc_rag_plus_ast
```

批量运行：

```powershell
python agent-lab/run_suite.py --output reports/W5_SUITE_RESULT.json
```

当前 suite 包含：

```text
case_001_safe_divide
case_002_normalize_username
case_003_display_name_fallback
case_004_empty_title_sentiment
```

当前结果：

```text
no_rag:           0/4 tests passed
grep_agent:       2/4 tests passed
token_rag:        0/4 tests passed
ast_rag:          3/4 tests passed
doc_rag:          0/4 tests passed
doc_rag_plus_ast: 4/4 tests passed
```

学习点：

> AST Guard 能拦截语法错误 patch，但不能证明语义正确；Harness 的测试结果才是最终验收信号。

> 对 Mini Claude Code 这类自带 grep / read file 能力的 Agent，RAG 的价值不是替代工具调用，而是在第一轮计划前提供更准的候选 `file/symbol/lines`，减少被关键词相似文件带偏的概率。

> 在 `case_004_empty_title_sentiment` 中，`ast_rag` 能找到 `sentiment_pipeline.py::build_sentiment_input`，但不知道历史实验要求使用 `body[:80]`；`doc_rag` 能找到历史 issue 和实验记录，但不知道要改哪个函数；`doc_rag_plus_ast` 同时具备文档约束和函数定位，因此通过测试。

## Real Agent Eval

生成 context pack：

```powershell
python agent-lab/build_context_pack.py --case eval-harness/cases/case_004_empty_title_sentiment --mode doc_rag_plus_ast --output reports/case_004_CONTEXT_PACK.md
```

离线检索指标：

```powershell
python agent-lab/eval_context_pack.py --output reports/W6_CONTEXT_METRICS.json
```

直连本地 OpenAI-compatible Ollama：

```powershell
python agent-lab/run_openai_context_eval.py --api-base http://127.0.0.1:11434/v1 --api-key ollama --model qwen2.5-coder:7b
```

通过 Mini Claude 跑真实 Agent：

```powershell
conda run -n fastapi-rag python agent-lab/run_mini_claude_context_eval.py --api-base http://127.0.0.1:11434/v1 --api-key ollama --model qwen2.5-coder:7b
```

一键总评：

```powershell
conda run -n fastapi-rag python agent-lab/run_full_eval.py --mini-claude-python D:/develop/Anaconda3/envs/fastapi-rag/python.exe
```
