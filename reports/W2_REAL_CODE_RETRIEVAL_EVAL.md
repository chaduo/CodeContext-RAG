# W2 Real Code Retrieval Eval

日期：2026-05-25

目标：

> 从 `sample_agent.py` 玩具样例推进到真实小代码集，验证 AST chunker 在真实项目文件上是否仍能支持函数/类级召回。

## 1. 业务问题

实验室代码问答不能只回答“可能在某个文件里”，而要能定位到具体函数、类和行号。否则新同学仍然需要自己翻文件，Agent 后续也难以拿到可编辑的上下文。

## 2. 本轮测试文件

建议先上传或重新解析以下 4 个 Python 文件：

```text
test_docs/code_agent/memory.py
test_docs/code_agent/session.py
test_docs/code_agent/ast_guard.py
test_docs/code_agent/context_manager.py
```

不要一开始上传太多文件。先用小集合验证指标，方便定位问题。

实际解析结果：

| File | chunks | parser result |
|---|---:|---|
| memory.py | 26 | Finish parsing with Python AST chunker |
| session.py | 5 | Finish parsing with Python AST chunker |
| ast_guard.py | 6 | Finish parsing with Python AST chunker |
| context_manager.py | 9 | Finish parsing with Python AST chunker |

说明：

> 真实代码集已经不是普通文本切块，而是进入了 AST symbol chunker。相比旧知识库中 `memory.py=6 chunks`、`session.py=1 chunk` 的默认文本切块，新知识库能生成更细的函数/类级 chunk。

## 3. Retrieval Test Query Set

| ID | Query | Expected file | Expected symbol | Top1 symbol | Top3 contains expected | 备注 |
|---:|---|---|---|---|---|---|
| 1 | `memory.py 中 save_memory 函数负责什么？` | memory.py | save_memory | save_memory | true | keyword-only pass |
| 2 | `session.py 中 load_session 方法在哪里？` | session.py | load_session | load_session | true | keyword-only pass |
| 3 | `ast_guard.py 中 check_edit 做了哪些检查？` | ast_guard.py | check_edit | check_edit | true | keyword-only pass |
| 4 | `context_manager.py 中 compress_messages 负责什么？` | context_manager.py | compress_messages | budget_truncate_messages | true | Top1 偏到同文件相近函数 |
| 5 | `memory.py 中 MemoryPrefetch 类有什么作用？` | memory.py | MemoryPrefetch | MemoryPrefetch.settled | true | Top1 偏到类方法，Top3 包含类 chunk |

## 3.1 本轮实际结果

由于 `bge-m3@Ollama` 暂时无法连接，正式 hybrid retrieval 在 query embedding 阶段失败：

```text
ConnectionError: Failed to connect to Ollama.
```

因此本轮先跑了不依赖 Ollama 的 keyword-only 预评测，用来验证 AST metadata 和 symbol chunk 是否能被召回。

Top3 结果摘要：

| Query ID | Rank1 | Rank2 | Rank3 |
|---:|---|---|---|
| 1 | memory.py::save_memory | memory.py::build_memory_prompt_section | memory.py::select_relevant_memories |
| 2 | session.py::load_session | session.py::list_sessions | session.py::save_session |
| 3 | ast_guard.py::check_edit | ast_guard.py::check_syntax | ast_guard.py::check_mtime |
| 4 | context_manager.py::budget_truncate_messages | context_manager.py::compress_messages | context_manager.py::compress_tool_message |
| 5 | memory.py::MemoryPrefetch.settled | memory.py::MemoryPrefetch.__init__ | memory.py::MemoryPrefetch |

## 4. 指标计算

手动统计即可：

```text
symbol_hit@1 = Top1 symbol 等于 Expected symbol 的数量 / Query 总数
symbol_hit@3 = Top3 中包含 Expected symbol 的数量 / Query 总数
file_hit@1 = Top1 file 等于 Expected file 的数量 / Query 总数
```

本轮最低目标：

```text
symbol_hit@1 >= 3/5
symbol_hit@3 >= 5/5
file_hit@1 >= 4/5
```

本轮 keyword-only 预评测结果：

```text
file_hit@1 = 5/5
symbol_hit@1 = 3/5
symbol_hit@3 = 5/5
```

结论：

> 即使不走向量检索，AST chunker 写入的 `File/Symbol/Type/Lines` metadata 已经能让真实代码集达到 `symbol_hit@3=5/5`。Top1 失败主要发生在同文件、同类或相近职责函数之间，后续需要用 hybrid retrieval、reranker 或 query rewrite 进一步优化排序。

## 5. 记录模板

每条 query 记录下面三项：

```text
Query:
Expected symbol:
Top1 symbol:
Top3 是否包含 expected symbol:
```

如果失败，额外记录：

```text
失败类型：
- 文件错
- 文件对但 symbol 错
- 召回到同类函数
- 语义过宽
- embedding/关键词权重问题

可能原因：

下一步调整：
```

## 6. 面试可讲结论模板

如果结果达标，可以这样说：

> 我没有只用一个玩具文件验证 AST chunker，而是选取 `memory.py`、`session.py`、`ast_guard.py`、`context_manager.py` 组成小型真实代码集，设计 5 条函数/类定位 query，用 `symbol_hit@1` 和 `symbol_hit@3` 衡量召回效果。这样可以证明方案不只是 demo 可用，而是在接近真实项目的代码问答场景中也能定位到具体 symbol。
