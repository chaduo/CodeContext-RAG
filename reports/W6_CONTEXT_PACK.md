# W6 Context Pack: Doc RAG + AST Symbol

日期：2026-05-25

## 1. 目标

> 从“代码函数级定位”升级到“历史知识 + 代码 symbol 的任务上下文包”。

这个阶段不再证明 Agent 不会 grep，而是验证本地小模型常见的问题：

```text
只看代码 -> 不知道历史实验约束
只看文档 -> 不知道应该改哪个函数
文档 + AST symbol -> 同时获得约束和编辑点
```

## 2. 新增模式

```text
doc_rag:
  只检索 case/knowledge 下的历史 issue、实验记录等知识文档。

doc_rag_plus_ast:
  检索知识文档 + repo_before 中的 AST symbol chunk，形成最小 context pack。
```

## 3. 新增 Case

```text
case_004_empty_title_sentiment
```

任务背景：

> 新闻舆情分析项目中，标题为空的新闻样本会导致情感输入异常。历史 issue 记录过不能丢弃样本，实验记录说明最佳策略是标题为空时使用正文前 80 字；标题和正文都为空时才返回 `"unknown"`。

知识文档：

```text
knowledge/history_issue_empty_title.md
knowledge/experiment_title_fallback.md
```

目标代码：

```text
repo_before/sentiment_pipeline.py::build_sentiment_input
```

测试：

```text
tests/test_sentiment_pipeline.py
```

## 4. 对照结果

```text
grep_agent:
  找到 sentiment_pipeline.py 和 dataset_loader.py，但缺少历史实验约束，生成“空标题返回 None”的修复，测试失败。

ast_rag:
  命中 sentiment_pipeline.py::build_sentiment_input，但不知道 body[:80] 的实验结论，返回 unknown，测试失败。

doc_rag:
  命中历史 issue 和实验记录，但没有代码 symbol 定位，不生成 patch，测试失败。

doc_rag_plus_ast:
  命中历史 issue、实验记录和 build_sentiment_input，生成正确 patch，测试通过。
```

## 5. Suite 摘要

```text
no_rag:           0/4
grep_agent:       2/4
token_rag:        0/4
ast_rag:          3/4
doc_rag:          0/4
doc_rag_plus_ast: 4/4
```

## 6. 当前结论

> 对私有科研项目里的本地小模型 Agent，RAG 的价值不只是“找代码”，而是把历史 issue、实验记录和代码 symbol 组合成任务上下文包。`doc_rag_plus_ast` 在当前最小实验中证明：只有同时拿到历史约束和目标函数，Agent 才能生成满足测试的修复。

## 7. 下一步

- 把 `retrieve_context()` 的拼接结果显式格式化成 `ContextPack` schema。
- 为知识文档补充 metadata：`doc_type`、`project`、`module`、`status`、`related_symbols`。
- 增加 context pack 评估指标：`doc_hit@k`、`symbol_hit@k`、`constraint_hit@k`、`task_pass_rate`。

## 8. Mini Claude 接入

新增：

```text
agent-lab/build_context_pack.py
```

生成 context pack：

```powershell
cd 项目/agentic-rag
python agent-lab/build_context_pack.py `
  --case eval-harness/cases/case_004_empty_title_sentiment `
  --mode doc_rag_plus_ast `
  --output reports/case_004_CONTEXT_PACK.md
```

Mini Claude CLI 新增参数：

```text
--context-pack-file
```

运行方式：

```powershell
$env:PYTHONPATH = "D:/Desktop/研1/实习准备/agent开发/项目/claude-code-from-scratch-main"
cd 项目/agentic-rag/eval-harness/cases/case_004_empty_title_sentiment/repo_before
python -m agent `
  --context-pack-file D:/Desktop/研1/实习准备/agent开发/项目/agentic-rag/reports/case_004_CONTEXT_PACK.md `
  --accept-edits `
  "Fix the reported sentiment input bug, then run the relevant unittest."
```

说明：

> 当前接入方式是“任务前置注入”：Mini Claude 在第一轮 user prompt 中同时看到用户任务和 context pack。后续可以把它升级成工具调用或本地 retrieval API，但这个版本已经可以验证真实 Agent 是否会先读取候选函数、遵守历史实验约束并运行测试。
