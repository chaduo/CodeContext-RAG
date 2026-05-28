# W2 Report: RAGFlow Python AST Symbol Chunker

日期：2026-05-25

## 1. 目标

本报告记录 W2 的 RAGFlow AST Chunker 二开实验。

核心问题：

> RAGFlow 默认把 `.py` 文件当普通文本处理。对于代码问答和后续 Agent 编辑任务，这种切块方式能否支持函数/类级定位？如果不能，如何用最小侵入方式接入 Python AST Symbol Chunker？

W2 的目标不是引入更多框架，而是验证一个具体工程取舍：

```text
把代码结构化工作前移到入库阶段
  -> Python 文件按 class/function/method 切块
  -> chunk 文本中写入 File/Symbol/Type/Lines/ParentClass
  -> 查询阶段召回更短、更准的 symbol chunk
  -> 为后续 Agent patch 提供可定位上下文
```

## 2. 业务背景

项目场景是实验室私有项目协作：

- 代码、论文、README、实验记录分散。
- 私有代码和实验数据不能直接上传外部服务。
- 新同学需要快速理解项目结构和函数职责。
- Coding Agent 修改代码前需要知道具体文件、函数和行号。

因此，本项目需要的不是普通问答式 RAG，而是能支持代码定位、引用追踪和后续自动编辑的 Code RAG。

## 3. 技术取舍

### 3.1 为什么不从零写 RAG

RAGFlow 已经提供：

- 文档上传和管理。
- parser/chunker 调度。
- embedding 和索引。
- retrieval / rerank。
- answer prompt 和 citation。

所以本实验不重写整套 RAG，而是在 RAGFlow 现有链路中找到代码场景最薄弱的位置：`.py` 文件默认走普通文本 chunker。

### 3.2 为什么做 AST Chunker

普通文本 chunk 关注长度，代码 chunk 更关注结构。

对代码问答来说，系统需要知道：

```text
这是哪个文件？
这是函数、类还是方法？
symbol_name 是什么？
起止行号在哪里？
方法属于哪个 class？
```

W1 baseline 已经证明：

| 模式 | file_hit@1 | symbol_hit@1 |
|---|---:|---:|
| token_only | 15/30 | 0/22 |
| ast_metadata | 25/30 | 11/22 |

这说明 AST metadata 的价值不是让文本“更像”，而是让检索结果具备函数/类级定位能力。

### 3.3 为什么先写入 `content_with_weight`

本次没有直接修改 RAGFlow 的索引 schema，而是把 metadata 写入 chunk 文本：

```text
File: sample_agent.py
Symbol: Agent.run
Type: method
Lines: 2-3
ParentClass: Agent
```

原因：

- 最小侵入，不改 Elasticsearch/Infinity 字段映射。
- 复用 RAGFlow 原有 `tokenize_chunks`、embedding、indexing 和 citation 链路。
- 语法错误或异常情况可以回退默认 `TxtParser`。

代价：

- 当前不能直接做严格 metadata filter。
- 后续如果要结构化 citation 或 filter，需要再升级 schema。

## 4. RAGFlow 接入点

接入文件：

```text
项目/ragflow-fork/rag/app/naive.py
```

接入位置：

```text
naive.chunk()
  -> .py 文件
  -> parser_config.code_ast_chunk 默认为 True
  -> _python_ast_symbol_chunks(filename, binary)
  -> tokenize_chunks(chunks, doc, ...)
  -> embedding / indexing
```

fallback 策略：

```text
SyntaxError
  -> fallback to TxtParser

empty chunks
  -> fallback to TxtParser

other exception
  -> fallback to TxtParser
```

## 5. 容器内函数级验证

验证目标：

> 不依赖 UI，直接在 RAGFlow 容器里确认 AST chunker helper 和 `chunk()` 主链路能运行。

验证结果：

```text
valid_python_ast_chunks: 3/3
chunk_dict_generation: pass
syntax_error_fallback: pass
txt_unaffected: pass
py_compile naive.py: pass
```

坏语法 fallback 复测：

```text
WARNING:root:Python AST chunker fallback for broken.py: syntax error: invalid syntax (<unknown>, line 1)
callbacks= [(0.1, 'Start to parse.'), (0.8, 'Finish parsing.')]
chunks= 1
has_symbol= False
content= \ndef broken(:\n    pass\n
```

`.txt` 非影响复测：

```text
callbacks= [(0.1, 'Start to parse.'), (0.8, 'Finish parsing.')]
chunks= 1
has_symbol= False
content= \nhello world\nthis is a txt file\n
```

说明：

> `broken.py` 证明 AST 解析失败时会安全回退到 RAGFlow 默认文本解析；`note.txt` 证明 AST hook 的影响范围只覆盖 `.py`，不会影响普通文本文件。

`chunk()` 返回字段包括：

```text
content_ltks
content_sm_ltks
content_with_weight
docnm_kwd
page_num_int
position_int
title_sm_tks
title_tks
top_int
```

结论：

> AST chunker 不只是本地函数验证，它已经可以生成 RAGFlow 后续 embedding/indexing 能消费的 chunk dict。

## 6. RAGFlow UI 真实链路验证

测试文件：

```text
项目/agentic-rag/test_docs/code_agent/sample_agent.py
```

测试代码：

```python
class Agent:
    async def run(self):
        return "running"

    def plan(self, task):
        return f"plan: {task}"


def fetch_data():
    return []
```

任务日志：

```text
Finish parsing with Python AST chunker.
Generate 4 chunks
Embedding chunks (3.87s)
Indexing done (2.43s)
Task done (9.85s)
```

Chunk preview 结果：

| File | Symbol | Type | Lines | ParentClass |
|---|---|---|---|---|
| sample_agent.py | Agent | class | 1-6 |  |
| sample_agent.py | Agent.run | method | 2-3 | Agent |
| sample_agent.py | Agent.plan | method | 5-6 | Agent |
| sample_agent.py | fetch_data | function | 9-10 |  |

结论：

> RAGFlow UI 上传真实 `.py` 文件后，确实走到了 Python AST chunker，并生成了 class/method/function 四个 symbol-level chunks。

## 7. Retrieval Test 验证

Query：

```text
sample_agent.py 中 Agent.run 方法在哪里？
```

Top results：

| Rank | Symbol | Type | Lines | 结果 |
|---:|---|---|---|---|
| 1 | Agent.run | method | 2-3 | symbol_hit@1 pass |
| 2 | Agent | class | 1-6 | file_hit@1 pass |
| 3 | fetch_data | function | 9-10 | unrelated |
| 4 | Agent.plan | method | 5-6 | same class, different method |

Query：

```text
Query: sample_agent.py 中 fetch_data 函数返回什么？
Expected symbol: fetch_data
Top1 symbol: fetch_data
Top3 是否包含 expected symbol: true
Result: symbol_hit@1 pass
```

Top results：

| Rank | Symbol | Type | Lines | 混合相似度 | 关键词相似度 | 向量相似度 | 结果 |
|---:|---|---|---|---:|---:|---:|---|
| 1 | fetch_data | function | 9-10 | 34.18 | 9.82 | 91.02 | symbol_hit@1 pass |
| 2 | Agent | class | 1-6 | 28.53 | 4.92 | 83.60 | same file |
| 3 | Agent.run | method | 2-3 | 28.29 | 4.92 | 82.80 | same file, different symbol |
| 4 | Agent.plan | method | 5-6 | 28.27 | 4.92 | 82.75 | same file, different symbol |

Retrieval Test 小结：

| Query | Expected symbol | Top1 symbol | 结果 |
|---|---|---|---|
| `sample_agent.py 中 Agent.run 方法在哪里？` | `Agent.run` | `Agent.run` | symbol_hit@1 pass |
| `sample_agent.py 中 fetch_data 函数返回什么？` | `fetch_data` | `fetch_data` | symbol_hit@1 pass |

结论：

> 在干净测试知识库中，RAGFlow 能基于 AST chunker 生成的 symbol metadata，把 `Agent.run` 和 `fetch_data` 都检索到 Top1。这说明当前最小接入方案已经能支持函数/方法级定位。

## 8. Chat 验证

Chat 正确绑定测试知识库后，回答：

```text
File: sample_agent.py
Symbol: Agent.run
Type: method
Lines: 2-3

async def run(self):
    return "running"
```

结论：

> Chat 层已经能引用 AST chunker 生成的 symbol metadata，说明 parser、indexing、retrieval、prompt injection 和 answer generation 的最小链路已跑通。

## 9. Ablation：AST Hook 开关对比

| 模式 | chunks | 是否有 symbol metadata | 说明 |
|---|---:|---|---|
| code_ast_chunk=True | 4 | 是 | class/function/method 级切块 |
| code_ast_chunk=False | 1 | 否 | RAGFlow 默认文本 chunk |

结论：
对同一个 `sample_agent.py`，关闭 AST hook 时，RAGFlow 默认 `TxtParser` 只生成 1 个普通文本 chunk，虽然保留了代码内容，但没有 `Symbol`、`Type`、`Lines` 等结构化信息，无法直接支持函数/方法级定位。

开启 AST hook 后，系统生成 4 个 symbol-level chunks，分别对应 `Agent`、`Agent.run`、`Agent.plan` 和 `fetch_data`，并在 chunk 文本中保留文件名、符号名、类型和行号。

这说明 AST chunker 的收益不是简单改变切片数量，而是把代码 RAG 从文本级/文件级检索推进到 class/function/method 级定位，为后续 citation、Agent 编辑和 patch 验证提供更准确的上下文。


## 10. 排障记录

### 10.1 embedding bind 502

现象：

```text
Fail to bind embedding model: (status code: 502)
```

原因：

> 知识库绑定 `bge-m3@Ollama`，但 RAGFlow 容器无法稳定访问 Ubuntu 主机上的 Ollama embedding 服务。

学习点：

> 文档入库前，RAGFlow 会先调用 embedding model 做 bind check；embedding 不通时，chunker 不会执行。

### 10.2 Retrieval Test 102

现象：

```text
102 Internal server error
```

原因：

> 检索测试阶段需要对用户 query 做 embedding，`encode_queries(query)` 调用 Ollama 失败。

学习点：

> RAG 检索时不仅文档要 embedding，用户 query 也要实时 embedding。文档入库成功不代表检索一定成功。

### 10.3 Chat 知识库为空

现象：

```text
以下是知识库：

以上是知识库。
```

原因：

> Chat Assistant 没有绑定包含 `sample_agent.py` 的知识库。

解决：

> 在 Chat 设置中打开 `Knowledge Bases / 知识库`，选择测试知识库并保存。

学习点：

> Retrieval Test 成功只说明检索层没问题；Chat 还需要 Assistant 正确绑定知识库，并把 retrieved chunks 注入 prompt。

## 11. 当前结论

本次实验已经验证：

```text
chunker: pass
indexing: pass
retrieval test: pass
chat knowledge binding: pass
answer generation: pass
```

面试可讲结论：

> 我在 RAGFlow 的 `naive.py::chunk` 中为 `.py` 文件加入 Python AST Symbol Chunker，让代码按 class、method、function 切块，并把 File、Symbol、Type、Lines 写入 chunk 文本。通过真实 UI 上传 `sample_agent.py` 验证后，RAGFlow 生成 4 个 symbol-level chunks，完成 embedding 和索引；Retrieval Test 中 `Agent.run` 命中 Top1；Chat 绑定对应知识库后，能正确回答 `sample_agent.py::Agent.run` 的文件、符号类型和行号。这说明 AST chunker 已经进入 RAGFlow 的真实 parser、retrieval 和 answer 链路。

## 12. 业务场景、技术取舍与指标验证

业务场景：

> 实验室私有项目里的代码问答不能只定位到相关文件，还需要定位到具体函数、方法和行号，这样新同学才能快速理解代码职责，后续 Agent 修改代码时也能拿到可引用、可编辑的上下文。

技术取舍：

> 本次没有重写 RAGFlow 的 RAG 链路，也没有一开始改索引 schema，而是在默认 `.py -> TxtParser` 路径前加入最小侵入的 AST chunker hook。Python 文件优先走 AST 切块，异常时回退默认文本切块，先用低风险方式验证收益。

指标验证：

> `sample_agent.py` 上传后生成 4 个 symbol-level chunks；Retrieval Test 中 `Agent.run` 和 `fetch_data` 都实现 `symbol_hit@1`；Chat 绑定对应知识库后能正确引用 `File/Symbol/Type/Lines`。这说明当前方案已经能支持函数/方法级定位。

## 13. 下一步

下一步从单文件样例进入小型真实代码集验证：

```text
1. 选择 3-5 个真实 Python 文件。
2. 重新上传或重新解析。
3. 记录每个文件生成的 symbol chunk 数量。
4. 设计 5 条函数/方法定位 query。
5. 统计 symbol_hit@1 / symbol_hit@3。
```
