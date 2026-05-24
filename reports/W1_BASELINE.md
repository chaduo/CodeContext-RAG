# W1 Baseline Report: Code RAG Retrieval Evaluation

日期：2026-05-24

## 1. 目标

本报告用于记录 W1 Day 6 的代码 RAG 检索基线实验。

核心问题：

> 普通 token chunk 和 AST metadata chunk 在代码问答检索中有什么差异？

今天不改 RAGFlow 主流程，只在 `rag-baseline/` 中建立可复现评测闭环，为 W2 接入 RAGFlow AST chunker 做准备。

## 2. 实验对象

测试数据位于：

```text
项目/agentic-rag/rag-baseline/data/
```

当前包含 5 个代码文件：

```text
agent.py
memory.py
session.py
ast_guard.py
ast_chunker.py
```

评测集位于：

```text
项目/agentic-rag/rag-baseline/eval_set/code_queries.json
```

共 30 条 query，分为 5 类：

| 类型 | 数量 | 说明 |
|---|---:|---|
| file_role | 8 | 判断某个文件负责什么 |
| symbol_location | 8 | 定位函数、类或方法 |
| cross_file_flow | 6 | 跨模块流程问题 |
| detail_fact | 4 | 细节事实问题 |
| distractor | 4 | 干扰或容易误检索的问题 |

## 3. 对比模式

### token_only

所有文件都使用普通 token chunk：

```text
file_path
chunk_id
start_token
end_token
content
```

这种模式能做文本检索，但没有结构化 `symbol_name`。

### ast_metadata

Python 文件使用 AST 切块：

```text
file_path
chunk_id
symbol_name
symbol_type
start_line
end_line
content
```

这种模式能返回函数、类、方法级定位信息。

## 4. 指标定义

### file_hit@K

前 K 个检索结果中是否出现正确文件。

### content_hit@K

前 K 个检索结果的 `content` 中是否包含预期 symbol 字符串。

它表示“文本里碰巧出现了函数名”，但不代表系统结构化知道这是哪个函数。

### symbol_hit@K

前 K 个检索结果的 `symbol_name` 是否命中预期函数、类或方法。

它是代码 RAG 更关键的指标，因为它代表系统可以做函数级定位和引用。

### MRR

Mean Reciprocal Rank，衡量正确结果排得有多靠前。

如果正确结果排第 1，得分为 1；排第 2，得分为 0.5；排第 3，得分为 0.333。

## 5. 总体结果

| 模式 | chunks | file_hit@1 | file_hit@3 | file_mrr | content_hit@1 | content_hit@3 | symbol_hit@1 | symbol_hit@3 | symbol_mrr |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| token_only | 140 | 15/30 | 21/30 | 0.6028 | 3/22 | 7/22 | 0/22 | 0/22 | 0.0 |
| ast_metadata | 103 | 25/30 | 26/30 | 0.85 | 13/22 | 18/22 | 11/22 | 14/22 | 0.553 |

## 6. 分类型结果

### token_only

| 类型 | cases | file_hit@1 | file_mrr | symbol_hit@1 | symbol_mrr |
|---|---:|---:|---:|---:|---:|
| file_role | 8 | 2/8 | 0.3542 | N/A | N/A |
| symbol_location | 8 | 4/8 | 0.7188 | 0/8 | 0.0 |
| cross_file_flow | 6 | 5/6 | 0.8333 | 0/6 | 0.0 |
| detail_fact | 4 | 3/4 | 0.75 | 0/4 | 0.0 |
| distractor | 4 | 1/4 | 0.375 | 0/4 | 0.0 |

### ast_metadata

| 类型 | cases | file_hit@1 | file_mrr | symbol_hit@1 | symbol_mrr |
|---|---:|---:|---:|---:|---:|
| file_role | 8 | 7/8 | 0.875 | N/A | N/A |
| symbol_location | 8 | 8/8 | 1.0 | 6/8 | 0.8333 |
| cross_file_flow | 6 | 5/6 | 0.8333 | 1/6 | 0.1667 |
| detail_fact | 4 | 4/4 | 1.0 | 4/4 | 1.0 |
| distractor | 4 | 1/4 | 0.375 | 0/4 | 0.125 |

## 7. 关键观察

### 观察 1：AST metadata 显著提升文件级召回

`file_hit@1` 从 `15/30` 提升到 `25/30`。

这说明即使只看正确文件，结构化 chunk 也比普通 token chunk 更稳定。

### 观察 2：token_only 不具备结构化函数级定位能力

`token_only` 的 `symbol_hit@1` 和 `symbol_hit@3` 都是 `0/22`。

原因不是它完全找不到相关文本，而是普通 token chunk 没有 `symbol_name` 字段，无法结构化返回“这是哪个函数”。

### 观察 3：content_hit 和 symbol_hit 不是一回事

`token_only` 的 `content_hit@3` 为 `7/22`，说明有些 token chunk 内容里确实包含预期函数名。

但 `symbol_hit@3` 仍然是 `0/22`，说明它无法把结果提升成可引用、可定位的 symbol。

### 观察 4：AST metadata 对细节事实和函数定位最有效

在 `detail_fact` 上：

```text
file_hit@1: 4/4
symbol_hit@1: 4/4
```

在 `symbol_location` 上：

```text
file_hit@1: 8/8
symbol_hit@1: 6/8
```

这证明 AST chunk 特别适合回答：

```text
哪个函数负责？
这个类有哪些字段？
这个方法在哪里？
```

## 8. 失败 Case 分析

### q008：哪个文件把 Python 代码切成函数和类

`ast_metadata` top1 命中：

```text
ast_guard.py::extract_symbols
```

原因：

`extract_symbols` 也包含 functions/classes 相关词，和问题词面高度相似。

改进方向：

需要区分“安全检查中的结构提取”和“RAG chunker 中的代码切块”。后续可以通过 query rewrite 或文件级 metadata 提升。

### q017-q022：跨文件流程问题

`cross_file_flow` 的 `symbol_hit@1` 只有 `1/6`。

原因：

单个函数级 chunk 不一定覆盖完整流程。例如“会话保存并恢复”涉及 `session.py` 和 `agent.py`；“记忆预取并注入”涉及 `memory.py` 和 `agent.py`。

改进方向：

W2/W3 需要引入：

```text
multi-query
graph expansion
parent/neighbor symbol context
```

### q027-q030：干扰问题

`distractor` 表现弱，`file_hit@1` 为 `1/4`。

原因：

这些问题包含 Java、数据库、RAGFlow 等当前 baseline 数据集中不存在或不完整的信息，朴素词袋检索容易被高频词带偏。

改进方向：

需要加入：

```text
no-answer / insufficient-context 判断
negative query eval
reranker
```

## 9. 今日 RAG 知识总结

今天重点理解 Retrieval Evaluation。

### Hit@K

回答“前 K 个结果里有没有正确答案”。

适合衡量召回覆盖率。

### MRR

回答“正确答案排得有多靠前”。

比 Hit@K 更关注排序质量。

### file_hit / content_hit / symbol_hit

代码 RAG 需要区分三层能力：

```text
file_hit:
  找到正确文件。

content_hit:
  检索文本里出现了预期函数名。

symbol_hit:
  检索系统结构化返回了正确函数、类或方法。
```

核心结论：

> 对代码 RAG 来说，找到包含函数名的文本还不够；系统必须结构化知道这是哪个 symbol，才能支持函数级定位、引用和后续自动编辑。

## 10. 下一步

W1 Day 7 需要整理 W1 产物：

```text
1. 整理 RAGFLOW_HOOKS.md
2. 整理 W1_REVIEW.md
3. 将本报告作为 W2 AST chunker 二开的 baseline
4. 准备进入 W2：RAGFlow AST chunker 设计
```

W2 的第一步不应该直接硬改 RAGFlow，而是先写：

```text
docs/DESIGN_AST_CHUNKER.md
```

明确：

```text
AST chunker 输入输出
RAGFlow 接入点
metadata 如何进入索引
如何用本评测集比较 default vs ast_metadata
```
