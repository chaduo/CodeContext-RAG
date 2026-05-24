# CodeContext-Agent 主线卡

## 一句话定位

面向实验室私有项目协作的本地化 Code RAG + Coding Agent 系统：RAGFlow 负责私有知识库和上下文供给，Mini Claude Code 负责本地编码执行，AST Guard + Harness 负责安全与可评测。

## 真实场景

实验室新闻舆情分析相关项目存在保密要求，代码、数据、论文笔记、实验记录不能直接上传外部服务。同时资料分散，新同学入门时不知道先读哪些论文、项目做到哪一步、核心代码在哪里。

## 系统闭环

```text
私有代码/论文/实验记录
  -> RAGFlow 本地知识库
  -> AST Symbol Chunker 提升代码检索粒度
  -> Retrieval / Rerank 找到相关上下文
  -> Mini Claude Code 基于上下文生成代码或 patch
  -> AST Guard 做编辑前安全检查
  -> Harness 跑测试验证 patch
  -> 输出指标、报告和失败 case
```

## 为什么需要 RAGFlow

RAGFlow 是知识库层，解决代码、论文、实验记录的统一索引、检索、引用和上下文供给问题。

## 为什么需要 Mini Claude Code

Mini Claude Code 是本地 Agent runtime，解决工具调用、读写代码、生成 patch、运行测试和本地模型接入问题。

## 为什么不是直接用 Claude Code / Codex

外部产品能力强，但实验室私有项目有保密约束，并且需要可控、可观测、可二开的 Agent runtime。

## 当前可讲指标

```text
Context Manager:
48355 tokens -> 1963 tokens, saved 95.94%

AST Guard:
bad patch blocked 10/10, good patch accepted 10/10

AST Metadata Retrieval:
file_hit@1: 15/30 -> 25/30
symbol_hit@1: 0/22 -> 11/22
```

## 后续核心增强

- RAGFlow AST Chunker 二开。
- Mini Claude Code 接 RAG 上下文。
- Lightweight SWE-bench style Harness。
- CodeGraph 建模 import、call、class 关系。
- 本地模型能力不足时，用检索质量、上下文压缩、测试验证补足。
- 增量索引、并发编辑冲突、权限控制、引用追溯、延迟和并发压测。

## 每天开始前检查

```text
今天任务是否服务于私有项目协作场景？
今天是否有可运行功能？
今天是否有可复现实验指标？
今天是否有报告或 Notion 记录？
今天是否形成一句面试可讲结论？
今天是否需要 commit？
```
