# W1 Review: From Mini Agent Experiments to Code RAG Baseline

日期：2026-05-24

## 1. W1 总目标

W1 的目标不是直接做一个完整产品，而是把后续 CodeContext-Agent 主线需要的基础能力跑通：

```text
Mini Claude Code 实验能力
  -> 上下文压缩
  -> AST 安全编辑
  -> AST 代码切块
  -> RAGFlow 本地知识库
  -> RAGFlow hook 点定位
  -> Code RAG baseline 和检索评测
```

最终沉淀出的主线是：

> 面向实验室私有项目协作的本地 Code RAG + Coding Agent 系统。RAGFlow 负责私有知识库和上下文供给，Mini Claude Code 负责本地编码执行，AST Guard 和 Harness 负责安全与可评测。

## 2. 已完成产出

### 2.1 Context Manager

目标：验证长上下文压缩是否能降低 token 消耗，同时保留关键信息。

结果：

```text
no_compression: 48355 tokens
budget_only: 18550 tokens, saved 61.64%
budget_plus_stale_snip: 1963 tokens, saved 95.94%
key_fact_retention: 4/5
```

结论：

> 本地小模型和私有部署场景不能只依赖更大上下文窗口，需要通过预算截断、过期工具结果裁剪和关键信息保留来降低 token 成本。

### 2.2 AST Guard

目标：在 Agent 自动编辑代码前做安全检查，避免语法错误、关键结构误删和外部修改覆盖。

实现检查：

- `mtime` 校验：文件被外部修改时拒绝继续编辑。
- 语法检查：`ast.parse + compile`。
- 关键结构 diff：原始顶层函数和类不能凭空消失。

结果：

```text
bad patch blocked: 10/10
good patch accepted: 10/10
bad block rate: 100.0%
good false kill rate: 0.0%
```

结论：

> Coding Agent 不能只追求“能写代码”，还要有编辑前安全闸门，防止误删核心结构或覆盖用户修改。

### 2.3 AST Chunker

目标：用 Python AST 把代码从普通文本切块提升到函数/类级切块。

当前 `CodeChunk` metadata：

```text
file_path
symbol_name
symbol_type
start_line
end_line
content
```

后续 W2 需要增强：

```text
parent_class
method symbol: ClassName.method_name
fallback_reason
```

结论：

> 对代码 RAG 来说，metadata 不是附属信息，而是函数级定位、引用追踪和后续自动编辑的基础。

### 2.4 RAGFlow 本地跑通

目标：不从零搭 RAG，而是先用 RAGFlow 跑通本地知识库。

已完成：

- RAGFlow 本地 Docker 启动。
- 代码文件、README、实验文档上传。
- 问答链路跑通。
- 定位 Gemini SSL、429 quota、知识库污染、embedding 失败等问题。

关键排障：

- `502`：后端服务启动慢，RAGFlow server ready 后恢复。
- `Generate embedding error`：发生在 chunk 生成之后，说明不是 parser/chunker 失败。
- 回答找不到 `memory.py`：通常是知识库绑定、召回质量或污染文档问题。

结论：

> RAGFlow 提供了完整的工程链路：文档管理、解析、embedding、检索、rerank、prompt、citation。W2 的重点是二开其中的代码 chunker，而不是重写整套 RAG。

### 2.5 RAGFlow Hook 点

已经定位的 hook：

| 模块 | 文件/函数 | W2/W3 价值 |
| --- | --- | --- |
| chunker | `rag/svr/task_executor.py::build_chunks`，`rag/app/naive.py::chunk` | 接 AST chunker |
| embedding | `rag/svr/task_executor.py::embedding` | 加 chunk 日志、替换本地 embedding |
| retriever | `api/db/services/dialog_service.py::async_chat`，`rag/nlp/search.py::Dealer.retrieval` | 加 Multi-Query / HyDE |
| reranker | `rag/nlp/search.py::Dealer.rerank_by_model` | 接 BGE reranker 或做 A/B |
| answer/citation | `rag/prompts/generator.py::kb_prompt`，`rag/nlp/search.py::Dealer.insert_citations` | 注入 symbol metadata 和引用追踪 |

重要源码观察：

```text
rag/app/naive.py:
  .py 文件当前命中 txt/py/js/java/... 后缀分支
  当前 parser 是 TxtParser()
  后续进入 naive_merge() 和 tokenize_chunks()

rag/svr/task_executor.py:
  build_chunks() 生成 chunks
  Generate N chunks 后调用 embedding()
  embedding 失败日志为 Generate embedding error:...
```

结论：

> Python 代码在 RAGFlow 默认路径中被当作普通文本处理，这正是 W2 接 AST Symbol Chunker 的切入点。

## 3. W1 Baseline 评测

评测数据：

```text
data files: 5
eval queries: 30
query types: file_role, symbol_location, cross_file_flow, detail_fact, distractor
```

对比模式：

- `token_only`：普通 token chunk。
- `ast_metadata`：Python 文件按 AST 切成 class/function/method chunk，并加入 symbol metadata。

总体结果：

| 模式 | chunks | file_hit@1 | file_hit@3 | file_mrr | content_hit@1 | content_hit@3 | symbol_hit@1 | symbol_hit@3 | symbol_mrr |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| token_only | 140 | 15/30 | 21/30 | 0.6028 | 3/22 | 7/22 | 0/22 | 0/22 | 0.0 |
| ast_metadata | 103 | 25/30 | 26/30 | 0.85 | 13/22 | 18/22 | 11/22 | 14/22 | 0.553 |

核心结论：

> 普通 token chunk 可以粗略找到文件，但无法结构化返回函数/类；AST metadata 让代码 RAG 从文件级检索推进到 symbol 级定位。

## 4. 失败 Case 与后续改进

### 4.1 文件职责问题仍会被相似词干扰

例子：

```text
query: 哪个文件把 Python 代码切成函数和类
ast_metadata top1: ast_guard.py::extract_symbols
expected: ast_chunker.py
```

原因：

`extract_symbols` 也包含 functions/classes 等词，容易被词面匹配误导。

改进：

- 加文件级 metadata。
- 在 query rewrite 中区分“安全检查中的 symbol 提取”和“chunker 中的代码切块”。
- 增加模块职责摘要。

### 4.2 跨文件流程需要图关系或邻接上下文

例子：

```text
用户会话如何保存并在 Agent 中恢复
长期记忆如何异步预取并注入对话
```

原因：

这些问题跨越 `agent.py`、`session.py`、`memory.py`，单个函数 chunk 不一定覆盖完整流程。

改进：

- CodeGraph：import/call/class 关系。
- parent/neighbor symbol context。
- Multi-Query。

### 4.3 distractor 需要 no-answer 判断

例子：

```text
Java AST chunker 支持在哪里实现
数据库会话表在哪里定义
```

原因：

当前数据集不包含这些能力，但检索系统仍会返回相似 chunk。

改进：

- insufficient-context 判断。
- reranker。
- negative query eval。

## 5. W1 学到的 RAG 概念

### Hit@K

衡量前 K 个结果中有没有正确答案。

### MRR

衡量正确答案排得有多靠前。

### file_hit / content_hit / symbol_hit

代码 RAG 需要分层评估：

```text
file_hit:
  是否找到正确文件。

content_hit:
  检索文本中是否出现预期 symbol 字符串。

symbol_hit:
  检索系统是否结构化返回正确函数、类或方法。
```

核心理解：

> 对代码 RAG 来说，找到包含函数名的文本还不够；系统必须结构化知道这是哪个 symbol，才能支持函数级定位、引用和自动编辑。

## 6. 面试可讲结论

短版：

> 我先用 RAGFlow 跑通本地私有知识库，再做了一个代码 RAG baseline。实验发现普通 token chunk 的 `symbol_hit@1` 为 0/22，说明它无法结构化定位函数；引入 AST metadata 后，`file_hit@1` 从 15/30 提升到 25/30，`symbol_hit@1` 从 0/22 提升到 11/22。因此 W2 的重点是把 AST Symbol Chunker 接入 RAGFlow 的 chunker hook。

扩展版：

> 这个项目不是单纯问答 demo，而是围绕私有代码协作场景做工程化闭环：RAGFlow 管理私有代码和文档，AST chunker 提升代码检索粒度，Mini Claude Code 负责本地编码执行，AST Guard 和 Harness 验证自动修改是否安全有效。

## 7. W2 入口

W2 不直接硬改 RAGFlow 主流程，先完成设计：

```text
docs/DESIGN_AST_CHUNKER.md
```

必须回答：

```text
为什么默认 chunker 不适合代码？
AST chunker 输入/输出是什么？
metadata 如何进入 RAGFlow chunk？
失败时如何 fallback？
如何复用 30 条 eval set 验证效果？
```

下一步：

```text
W2 Day 1: 完成 AST Chunker 设计初稿。
W2 Day 2: 精读 RAGFlow chunker hook。
W2 Day 3: 增强 AST metadata schema。
```
