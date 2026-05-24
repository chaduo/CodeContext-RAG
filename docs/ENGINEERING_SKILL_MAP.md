# 开发岗能力映射与学习补齐计划

日期：2026-05-24

这份文档用于把“开发岗核心要求”映射到 CodeContext-Agent 项目中。目标不是把所有热门框架都学一遍，而是让每个知识点都能转化成可运行功能、可复现实验、可量化指标和面试可讲结论。

## 1. 总原则

后续学习不按“工具清单”推进，而按工程能力推进：

```text
业务场景
  -> 技术方案
  -> 可运行系统
  -> 可观测指标
  -> 失败 case
  -> 简历和面试叙事
```

当前主线保持不变：

> CodeContext-Agent：面向实验室私有项目协作的本地化 Code RAG + Coding Agent 系统。

所有新增知识都要回答一个问题：

> 它能不能让这个系统更像真实可落地的工程项目？

## 2. 开发岗能力映射

| 开发岗能力 | 在本项目中的落点 | 产出物 | 指标 |
| --- | --- | --- | --- |
| 系统设计 | RAGFlow + Mini Claude Code + AST Guard + Harness 架构设计 | 架构图、DESIGN 文档 | 模块边界清晰、数据流可解释 |
| 高可用/并发 | RAG query、embedding、Agent patch 的并发执行和冲突处理 | 压测脚本、并发实验报告 | QPS、P95/P99、成功率 |
| 性能优化 | token 压缩、检索 top-k、embedding batch、缓存 | benchmark 报告 | token 降低、延迟降低、命中率提升 |
| 成本优化 | 本地小模型 + 更短上下文 + 缓存复用 | 成本/资源记录 | token、显存、调用次数 |
| 监控告警 | Prometheus 指标、日志、trace | metrics endpoint、Grafana 截图 | QPS、错误率、latency、cache hit |
| 日志排查 | RAGFlow 解析失败、embedding 失败、Agent 工具失败 | failure case report | 错误类型、定位路径、修复方案 |
| 工程实现 | 可维护代码、测试、CLI/API、Docker | repo、README、测试 | pytest pass、可复现命令 |
| Agent 框架能力 | Mini Claude Code runtime、tool calling、memory、session | Agent 实验报告 | tool success rate、patch pass rate |
| 业务理解 | 实验室私有协作、论文入门、项目进度理解 | 项目故事、用户问题集 | query 覆盖率、入门时间假设 |
| ROI 评估 | 是否真的提高检索/编码/协作效率 | W1/W2/W5 reports | hit@k、pass rate、latency、人工步骤减少 |

## 3. 哪些内容必须加入

### 3.1 FastAPI

必须加入，但不用从零做一个无关 demo。

加入方式：

- 给 `rag-baseline` 或后续 `agent-service` 包一层最小 API。
- 提供 `/retrieve`、`/answer`、`/patch`、`/metrics` 这类接口。
- 用 Pydantic 定义请求和响应 schema。

面试可讲：

> 我不只做了脚本级 demo，还把检索和 Agent 能力封装成服务接口，便于后续接 UI、压测和监控。

### 3.2 Docker / Docker Compose

必须加入。

加入方式：

- RAGFlow 已经通过 Docker Compose 跑通。
- 后续给自建 baseline / harness / agent-service 增加 Dockerfile。
- 最终提供一键启动命令。

指标：

- 冷启动时间。
- 服务端口。
- 依赖清单。
- 是否可复现。

### 3.3 Redis 缓存

建议加入，适合 W6-W7。

加入方式：

- 缓存 query embedding。
- 缓存 retrieval result。
- 缓存 LLM response 或 rerank result。

指标：

- cache hit rate。
- P95 latency 降低。
- embedding 调用次数降低。

### 3.4 Prometheus / Grafana

必须加入一个最小版本。

加入方式：

- 暴露 `/metrics`。
- 记录 retrieval latency、top-k、hit count、error count、Agent patch latency。
- Grafana 可后置，先确保 Prometheus metrics 能被抓取。

面试可讲：

> 我把 RAG 和 Agent 系统的核心链路指标暴露出来，不只看最终回答，还能定位慢在哪里、错在哪里。

### 3.5 压测与并发

必须加入，但规模不用大。

加入方式：

- 用 Locust、wrk、ab 或 Python async 脚本压测。
- 并发级别先做 1/3/5/10。
- 重点观察 RAG query、Agent patch、harness run 的耗时和失败率。

指标：

- QPS。
- P50/P95/P99 latency。
- error rate。
- concurrent_success_rate。

### 3.6 日志与故障排查

必须加入。

加入方式：

- 结构化日志：query_id、file_path、symbol_name、latency、error_type。
- 专门记录 RAGFlow 解析失败、embedding 失败、citation 错误、Agent 工具失败。

面试可讲：

> 我把失败 case 当作系统设计输入，而不是只展示成功 demo。

### 3.7 RAG 评估工具

必须学习概念，但不一定马上引入大型框架。

优先顺序：

1. 先保留自建 eval：file_hit、symbol_hit、content_hit、MRR。
2. 后续补 DeepEval / RAGAs，用于 answer faithfulness、answer relevancy。
3. 如果工具接入成本太高，先写 LLM-as-Judge 的最小脚本。

## 4. 哪些内容暂时只做认知了解

这些内容有价值，但现在不应该抢主线。

| 内容 | 当前策略 | 原因 |
| --- | --- | --- |
| LangChain | 了解 LCEL 和 tool abstraction | 本项目已有 Mini Claude Code runtime，不需要重写 |
| LlamaIndex | 了解 chunking、query transform、rerank | 可借鉴思想，但不替代 RAGFlow |
| Dify | 了解产品化工作流 | 与当前二开主线重叠，暂不投入 |
| AutoGen / CrewAI | W6 后再看 | Multi-Agent 会分散主线，等单 Agent + harness 稳定后再做 |
| Milvus | 认知学习，暂不强制接入 | RAGFlow 内部已有检索存储，当前重点不是换向量库 |
| LangSmith | 可用 LangFuse/OpenTelemetry 替代 | 外部服务可能和本地私有部署目标冲突 |
| vLLM / SGLang | W7 进入 | 先把 RAG 和 harness 做稳，再优化推理 |

## 5. 资源学习优先级

### P0：必须补，和当前项目强相关

- FastAPI：服务化接口、Pydantic schema、async。
- Docker / Compose：可复现部署。
- Prometheus Python Client：核心指标暴露。
- Redis：缓存 query、embedding、retrieval。
- RAG evaluation：Hit@K、MRR、faithfulness、answer relevancy。
- Agent tool calling：tool schema、错误重试、fallback。

### P1：每周抽时间补

- HuggingFace NLP Course：embedding、transformer、tokenization。
- Datawhale《动手学大模型应用开发》：RAG/Agent 工程实现。
- Lil'Log / Chip Huyen：Agent、RAG、LLM 系统设计。
- Interactive Transformer Explainer：补模型基础直觉。

### P2：后置，不作为当前交付

- AutoGen / CrewAI。
- Dify。
- 完整 Milvus 集群。
- 大规模 vLLM serving。
- 复杂 ELK 日志栈。

## 6. W2-W8 调整后的工程化路线

### W2：RAGFlow AST Chunker + RAG 评估

学习补齐：

- RAG chunking strategy。
- metadata filtering。
- retrieval evaluation。

工程产出：

- RAGFlow AST chunker 设计文档。
- 接入或模拟接入 AST chunker。
- 30 条 eval set 对比默认 chunk 与 AST chunk。

指标：

- file_hit@k。
- symbol_hit@k。
- content_hit@k。
- MRR。

### W3：服务化与 Query Enhancement

学习补齐：

- FastAPI。
- Pydantic。
- HyDE / Multi-Query / Hybrid Search / Rerank。

工程产出：

- `agent-service` 或 `rag-baseline-api`。
- `/retrieve` API。
- `/eval` API 或 CLI。

指标：

- API latency。
- retrieval hit@k。
- rerank 前后对比。

### W4：Mini Claude Code 接 RAG 上下文

学习补齐：

- Agent tool calling。
- ReAct / plan-act-observe。
- tool failure retry。

工程产出：

- Agent 在编辑前检索 RAG context。
- 对比 no RAG / token RAG / AST RAG。

指标：

- prompt tokens。
- tool call count。
- patch apply rate。
- pytest pass rate。

### W5：AST Guard + Lightweight Harness

学习补齐：

- SWE-bench harness 思路。
- patch apply。
- pytest 自动验证。

工程产出：

- 10-20 个本地 coding cases。
- 自动 run case。
- 自动记录 pass/fail。

指标：

- patch_apply_rate。
- pytest_pass_rate。
- bad_patch_block_rate。
- false_kill_rate。

### W6：缓存、日志、监控

学习补齐：

- Redis。
- Python logging / structlog。
- Prometheus metrics。

工程产出：

- retrieval cache。
- structured logs。
- `/metrics` endpoint。

指标：

- cache hit rate。
- P95/P99 latency。
- error rate。
- embedding call reduction。

### W7：本地模型与并发压测

学习补齐：

- Ollama / vLLM / SGLang 选型。
- async I/O。
- batch embedding。
- simple load test。

工程产出：

- 本地模型接入实验。
- 1/3/5/10 并发压测。
- 资源和延迟报告。

指标：

- QPS。
- P50/P95/P99。
- concurrent_success_rate。
- memory usage。

### W8：展示、简历、系统设计

学习补齐：

- LLM 应用系统设计题。
- 项目 ROI 表达。
- 面试叙事。

工程产出：

- README。
- 架构图。
- 技术博客 2-3 篇。
- demo 截图/视频。
- 简历项目描述。

指标：

- 可复现命令数量。
- 报告数量。
- 核心指标表。
- 失败 case 总结。

## 7. 简历能力对齐

最终简历不能只写“使用 RAGFlow / LangChain / Docker”，要写工程结果。

推荐表达方式：

```text
基于 RAGFlow 构建本地私有 Code RAG 知识库，面向实验室新闻舆情分析项目统一索引代码、论文和实验记录；实现 AST Symbol Chunker，将 Python 代码按函数/类切分并写入 file_path、symbol_name、start_line 等 metadata，在 30 条代码检索评测集中 file_hit@1 从 15/30 提升到 25/30，symbol_hit@1 从 0/22 提升到 11/22。
```

```text
设计 Mini Claude Code + RAGFlow 的本地 coding workflow，引入 AST Guard 和 lightweight harness，对 Agent 生成 patch 进行语法、mtime、结构 diff 和 pytest 验证，沉淀 patch_apply_rate、pytest_pass_rate、bad_patch_block_rate 等指标。
```

后续补齐生产化后可继续加入：

```text
为检索服务接入 Redis 缓存和 Prometheus 指标，记录 retrieval latency、cache hit rate、error rate，并通过并发压测评估 P95/P99 延迟和吞吐。
```

## 8. 每天学习检查表

每天至少补一个开发岗知识点，但必须和当天项目任务绑定。

```text
今天补的知识点是什么？
它对应系统设计、工程实现、业务理解中的哪一类？
它有没有进入代码、报告或指标？
它能不能写进简历或面试回答？
如果不能，它是否只是认知了解，不占用主线时间？
```

每天结束时保留四样东西：

```text
一个可运行命令
一个实验结果
一个指标
一句面试可讲结论
```
