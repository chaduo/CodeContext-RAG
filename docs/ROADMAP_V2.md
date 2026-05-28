# CodeContext-Agent 最终学习计划 V2

日期：2026-05-24

定位：这份文档是后续每天学习与开发的唯一执行入口。旧的 `W2-W8详细计划.md` 只作为参考，不再作为主控。

## 0. 总目标

在 2026-07-12 前完成一个可投递、可讲清楚、可复现的实习项目：

> CodeContext-Agent：面向实验室私有项目协作的本地化 Code RAG + Coding Agent 系统。

项目主线：

```text
私有代码 / 论文 / 实验记录
  -> RAGFlow 本地知识库
  -> AST Symbol Chunker 提升代码检索粒度
  -> Retrieval / Rerank 找到相关上下文
  -> Mini Claude Code 基于上下文执行编码任务
  -> AST Guard 做编辑前安全检查
  -> Harness 跑测试验证 patch
  -> 日志 / 监控 / 压测 / 报告支撑工程化叙事
```

最终希望面试官听到的是：

> 这不是一个普通 RAG demo，而是一个围绕私有项目协作、代码检索、Agent 编码、安全编辑、自动评测和生产化观测构建的完整工程系统。

## 0.1 主线约束

后续所有学习和开发都围绕四类约束推进：

| 约束 | 本项目中的含义 | 面试时要讲清楚 |
| --- | --- | --- |
| 业务场景 | 实验室私有代码、论文、实验记录分散，新同学上手慢 | 用户是谁、痛点是什么、为什么不能用纯云端工具 |
| 准确率 | 普通 RAG 只能粗粒度命中文件，代码问题需要函数/类级定位 | 为什么做 AST chunk、file_hit 和 symbol_hit 怎么证明 |
| 性能/成本 | 本地模型和私有部署不能每次整仓扫描或塞大上下文 | token、latency、cache、top-k、增量索引怎么考虑 |
| 安全/可验证 | Agent patch 可能语法错误、误删结构、覆盖用户修改 | AST Guard、mtime、Harness、pytest 怎么兜底 |

默认技术策略：

```text
先用最小方案证明问题和收益
  -> 再决定是否引入新框架或中间件
  -> 每个新增模块必须绑定指标
```

因此，当前不以“接入更多框架”为目标，而以这些问题为目标：

```text
检索是否更准？
上下文是否更短？
延迟是否可测？
失败是否可定位？
修改是否可验证？
面试是否讲得出取舍？
```

## 1. 最终产出清单

### 1.1 项目产出

- RAGFlow 本地可运行知识库。
- RAGFlow hook 点阅读笔记。
- Python AST Symbol Chunker。
- RAG baseline 与 30 条代码检索评测集。
- RAGFlow AST chunker 二开方案或最小接入原型。
- Mini Claude Code 接 RAG 上下文的工作流。
- AST Guard 安全编辑检查。
- Lightweight SWE-bench style Harness。
- CodeGraph 原型。
- FastAPI 服务接口。
- Redis 缓存。
- Prometheus metrics。
- 并发压测脚本。
- 结构化日志和失败 case 报告。

### 1.2 文档产出

- `docs/PROJECT_STORY.md`：项目主线。
- `docs/ENGINEERING_SKILL_MAP.md`：开发岗能力映射。
- `docs/ROADMAP_V2.md`：最终学习计划。
- `docs/RAGFLOW_HOOKS.md`：RAGFlow hook 点。
- `reports/W1_BASELINE.md`：W1 baseline 报告。
- `reports/W2_AST_CHUNKER.md`：W2 AST chunker 报告。
- `reports/W3_SERVICE_API.md`：W3 服务化报告。
- `reports/W4_AGENT_RAG.md`：W4 Agent + RAG 报告。
- `reports/W5_HARNESS.md`：W5 harness 报告。
- `reports/W6_OBSERVABILITY.md`：W6 监控与压测报告。
- `reports/W7_CODEGRAPH_LOCAL_MODEL.md`：W7 CodeGraph 与本地模型报告。
- `reports/W8_FINAL_SUMMARY.md`：最终总结。

### 1.3 求职产出

- 一页中文简历投递版。
- 项目 README。
- 架构图。
- 指标表格。
- 2-3 篇技术复盘文章。
- 3 分钟项目讲稿。
- 10 个面试高频问题回答。
- demo 截图或短视频。

## 2. 每天固定节奏

每天按这个顺序执行，不随意跳：

```text
1. 5 分钟：确认今天是 ROADMAP_V2 的哪一天
2. 20-30 分钟：补一个概念
3. 2-3 小时：完成一个可运行功能
4. 30-60 分钟：跑一个可复现实验
5. 30 分钟：写报告或 Notion 复盘
6. 5 分钟：决定是否 commit
```

每天必须留下四样东西：

```text
一个可运行命令：
一个实验结果：
一个指标：
一句面试可讲结论：
```

每天额外补一张“面试取舍卡”：

```text
业务问题：
为什么不用更简单方案：
为什么不用更复杂方案：
本方案收益：
本方案代价：
指标或验证方式：
面试回答：
```

每天必须检查：

```text
今天是否服务于私有项目协作场景？
今天是否服务于 Code RAG + Coding Agent 主线？
今天是否产生可复现结果？
今天是否能写进简历或面试？
今天是否需要 commit？
```

轻量日最低标准：

```text
读 20 分钟
跑 1 个命令
写 5 行复盘
保留 1 个指标或错误记录
```

完整日标准：

```text
完成 1 个功能
跑 1 组对比实验
更新 1 份报告
提交 1 个 commit
沉淀 1 句面试话术
```

## 3. 学习资源取舍

### 3.1 必须学，且要进入项目

- FastAPI：服务化接口。
- Pydantic：请求和响应 schema。
- Docker / Docker Compose：可复现部署。
- Redis：缓存 query、embedding、retrieval result。
- Prometheus：暴露系统指标。
- Python logging / structlog：结构化日志。
- pytest：harness 验证。
- RAG evaluation：Hit@K、MRR、faithfulness、answer relevancy。
- Agent tool calling：tool schema、重试、fallback。

### 3.2 需要理解，但不抢主线

- LangChain LCEL。
- LlamaIndex chunking / query transform。
- Milvus / Qdrant。
- RAGAs / DeepEval。
- vLLM / SGLang。
- LangFuse / OpenTelemetry。
- AutoGen / CrewAI。
- Dify。

### 3.3 当前不做完整大项目

暂时不单独做：

- 企业客服 RAG。
- 自动化投研 Agent。
- 完整 Multi-Agent 平台。

原因：

> 这些项目可以借鉴系统设计，但现在最重要的是把 CodeContext-Agent 做深、做实、做可评测。

## 4. 指标体系

### 4.1 RAG 检索指标

- `file_hit@1`
- `file_hit@3`
- `symbol_hit@1`
- `symbol_hit@3`
- `content_hit@1`
- `content_hit@3`
- `file_mrr`
- `symbol_mrr`

### 4.2 Agent 编码指标

- `prompt_tokens`
- `tool_call_count`
- `patch_apply_rate`
- `pytest_pass_rate`
- `task_success_rate`
- `bad_patch_block_rate`
- `false_kill_rate`

### 4.3 工程化指标

- `QPS`
- `P50 latency`
- `P95 latency`
- `P99 latency`
- `error_rate`
- `cache_hit_rate`
- `embedding_call_count`
- `concurrent_success_rate`

### 4.4 当前已知 baseline

```text
Context Manager:
48355 tokens -> 1963 tokens
saved 95.94%
key_fact_retention 4/5

AST Guard:
bad patch blocked 10/10
good patch accepted 10/10

RAG baseline:
token_only file_hit@1 15/30
token_only symbol_hit@1 0/22
ast_metadata file_hit@1 25/30
ast_metadata symbol_hit@1 11/22
```

## 5. W2-W8 总览

| 周次 | 日期 | 主题 | 核心产出 | 面试关键词 |
| --- | --- | --- | --- | --- |
| W2 | 2026-05-25 至 2026-05-31 | RAGFlow AST Chunker | AST chunker 设计与接入方案 | Code RAG、symbol-level retrieval |
| W3 | 2026-06-01 至 2026-06-07 | 服务化与检索增强 | FastAPI `/retrieve`、Docker、rerank 对比 | API 化、工程接口、RAG eval |
| W4 | 2026-06-08 至 2026-06-14 | Mini Claude Code 接 RAG | no RAG/token RAG/AST RAG 对比 | Agent context injection |
| W5 | 2026-06-15 至 2026-06-21 | Guard + Harness | 本地 coding benchmark | SWE-bench style eval |
| W6 | 2026-06-22 至 2026-06-28 | 监控、缓存、压测 | Redis、Prometheus、结构化日志 | 生产化、P95/P99、故障排查 |
| W7 | 2026-06-29 至 2026-07-05 | CodeGraph + 本地模型 | call graph、Ollama/vLLM 实验 | 跨文件依赖、本地模型 |
| W8 | 2026-07-06 至 2026-07-12 | 展示与求职 | README、博客、简历、讲稿 | 项目包装、系统设计 |

每周必须补充的工程取舍：

| 周次 | 必须讲清楚的取舍 | 必须记录的指标 |
| --- | --- | --- |
| W2 | 为什么在入库阶段做 AST chunk，而不是查询时让 Agent 全仓搜索 | file_hit、symbol_hit、chunk count、fallback |
| W3 | 为什么先服务化 `/retrieve`，再谈复杂 Agent | API latency、top-k latency、error rate |
| W4 | 为什么 AST RAG 上下文比 no RAG/token RAG 更适合 Agent 编码 | prompt_tokens、context precision、patch apply |
| W5 | 为什么需要 Guard + Harness，而不是只相信模型输出 | bad_patch_block、false_kill、pytest_pass |
| W6 | 为什么缓存、日志、监控是工程系统必须项 | P50/P95、cache hit、error type |
| W7 | 为什么 CodeGraph 解决跨文件问题，为什么本地模型需要更强上下文供给 | cross-file hit、latency、token |
| W8 | 如何把业务问题、技术取舍、指标、失败 case 讲成完整项目 | 3 分钟讲稿、10 个问题回答 |

## 6. W2：RAGFlow AST Chunker

时间：2026-05-25 至 2026-05-31

目标：

> 把“为什么代码 RAG 需要 AST chunk”做成可复现实验和可接入 RAGFlow 的设计方案。

### Day 1：W1 复盘与 W2 设计

学习：

- RAG chunking strategy。
- 为什么代码不同于普通文档。
- 业务约束如何影响 chunker 设计。

任务：

- 写 `reports/W1_REVIEW.md`。
- 写 `docs/DESIGN_AST_CHUNKER.md` 初稿。
- 明确 RAGFlow 默认 chunker 对 Python 文件的处理路径。
- 用 1 张取舍卡说明：为什么选择 AST chunker，而不是直接上更多 Agent 框架。

命令：

```powershell
cd "D:\Desktop\研1\实习准备\agent开发\项目\agentic-rag"
git log --oneline -5
```

验收：

- W1 成果和指标全部归档。
- 能用 3 句话讲清楚 W2 为什么做 AST chunker。
- 能说清楚 AST chunker 对准确率、token、时延和二开风险的影响。

面试句：

> 普通 RAG 对代码的切块缺少结构语义，所以我把代码按 AST 函数和类切分，并在 metadata 中保留 symbol 和行号。这样查询时可以直接召回相关函数，而不是让 Agent 读取整文件，能同时提升定位准确率并减少无关上下文。

### Day 2：RAGFlow chunker hook 精读

学习：

- RAGFlow 文档解析与 chunk 流程。
- parser、chunk、embedding 的关系。

任务：

- 更新 `docs/RAGFLOW_HOOKS.md`。
- 精读 `rag/svr/task_executor.py::build_chunks`。
- 精读 `rag/app/naive.py::chunk`。
- 标出 `.py` 文件进入哪个 parser。
- 记录 AST hook 的 fallback 行为和对默认文件类型的影响。

验收：

- 至少 2 个 chunker hook 写清楚输入、输出、风险。
- 能解释为什么最小侵入接入比大改索引 schema 更稳。

面试句：

> 我先定位 RAGFlow 文档解析后进入 chunk 的位置，再设计最小侵入的 AST chunker 接入方案。`.py` 文件优先走 AST，语法错误或空 symbol 文件回退默认文本解析，避免影响 RAGFlow 原有稳定性。

### Day 3：AST chunker schema 定稿

学习：

- metadata schema。
- parent symbol。
- line span。
- metadata 对 citation、编辑定位和延迟的影响。

任务：

- 增强 `rag-baseline` 的 AST metadata。
- 增加 `parent_class`。
- 增加 method 符号名，如 `Agent._chat_openai`。
- 更新 eval set 中 expected_symbols。
- 记录 metadata 是否放入索引字段，还是先写入 `content_with_weight`。

验收：

- `CodeChunk` metadata 定稿。
- 至少能输出 class、function、method 三类 symbol。

面试句：

> 对代码 RAG 来说，metadata 不是附属信息，而是后续引用、定位、编辑和评测的基础。先把 metadata 写入 `content_with_weight` 可以复用 RAGFlow 原链路，后续再根据需要升级成真正的索引字段。

### Day 4：RAGFlow AST 接入设计

学习：

- fallback strategy。
- syntax parse failure handling。

任务：

- 完成 `docs/DESIGN_AST_CHUNKER.md`。
- 写清楚接入点、输入输出、fallback、风险。
- 非 Python 文件走默认 chunker。
- Python 语法解析失败时回退默认 chunker。

验收：

- 文档能让未来的自己按步骤改 RAGFlow。

面试句：

> 我没有直接替换所有切块逻辑，而是让 Python 文件走 AST chunker，其他文件保持默认路径，降低二开风险。

### Day 5：评测集质量提升

学习：

- Hit@K。
- MRR。
- content_hit 与 symbol_hit 的区别。

任务：

- 检查 30 条 eval query。
- 增加失败 case 分类。
- 输出 token_only vs ast_metadata 的失败样例。

验收：

- `eval_retrieval.py` 输出 overall + by_type 指标。
- 每类至少有一个失败分析。

面试句：

> 我没有只看回答是否像，而是用 file_hit、symbol_hit、MRR 衡量代码检索是否真的定位到正确结构。

### Day 6：W2 报告

学习：

- RAG failure analysis。

任务：

- 写 `reports/W2_AST_CHUNKER.md`。
- 包含设计、实现、指标、失败 case、下一步。

验收：

- 报告能独立说明 W2 做了什么、为什么做、效果如何。

### Day 7：W2 收尾与 commit

任务：

- 跑全部 eval。
- 更新 Notion。
- 整理 commit。
- 写 W3 入口任务。

验收：

- `git status` 干净。
- W2 有完整报告。

推荐 commit：

```text
feat: design ast chunker for code rag
eval: improve symbol-level retrieval metrics
report: summarize w2 ast chunker results
```

## 7. W3：服务化与检索增强

时间：2026-06-01 至 2026-06-07

目标：

> 把脚本级 baseline 变成可调用服务，并开始补开发岗必备的 API、Docker、接口设计能力。

### Day 1：FastAPI 入门并封装 `/retrieve`

学习：

- FastAPI route。
- Pydantic request/response。

任务：

- 新建 `agent-service/`。
- 实现 `/health`。
- 实现 `/retrieve`，调用现有 baseline。

验收：

```powershell
curl http://localhost:8000/health
```

### Day 2：服务化 eval

学习：

- API schema。
- error response。

任务：

- 实现 `/eval/retrieval` 或保留 CLI 但输出 JSON。
- 统一结果 schema。

验收：

- 服务接口能返回 top-k chunks 和 metadata。

### Day 3：Dockerfile

学习：

- Dockerfile。
- dependency isolation。

任务：

- 给 `agent-service` 写 Dockerfile。
- 写 README 复现命令。

验收：

```powershell
docker build -t codecontext-agent-service .
docker run -p 8000:8000 codecontext-agent-service
```

### Day 4：Hybrid Search 最小实验

学习：

- BM25。
- dense retrieval。
- score fusion。

任务：

- 在 baseline 中增加 BM25 或关键词分数。
- 对比 dense/token 与 hybrid。

验收：

- 至少输出一组 hybrid vs ast_metadata 对比。

### Day 5：Rerank 最小实验

学习：

- reranker 的作用。
- top-k before / after。

任务：

- 可先实现轻量规则 rerank。
- 后续再接 BGE reranker。

验收：

- 报告 rerank 对哪些 query 有帮助，哪些无帮助。

### Day 6：W3 报告

任务：

- 写 `reports/W3_SERVICE_API.md`。
- 包含 API、Docker、检索增强、失败 case。

### Day 7：W3 收尾

任务：

- 更新 README。
- 更新 Notion。
- commit。

面试句：

> 我把代码检索能力从脚本封装成 FastAPI 服务，方便接入 Agent、压测和监控，而不是停留在 notebook/demo。

## 8. W4：Mini Claude Code 接 RAG 上下文

时间：2026-06-08 至 2026-06-14

目标：

> 证明 RAGFlow / AST RAG 能提升 Mini Claude Code，而不是两个孤立项目。

### Day 1：Agent 上下文注入方案

学习：

- ReAct / Plan-Act-Observe。
- context injection。

任务：

- 阅读 Mini Claude Code agent 主循环。
- 设计 RAG context 注入位置。
- 写 `docs/DESIGN_AGENT_RAG.md`。

### Day 2：no RAG baseline

任务：

- 设计 5 个简单 coding tasks。
- 让 Agent 不使用 RAG 完成。
- 记录 token、tool call、成功/失败。

### Day 3：token RAG 对比

任务：

- Agent 编辑前调用 token chunk retrieval。
- 对比 no RAG。

### Day 4：AST RAG 对比

任务：

- Agent 编辑前调用 AST metadata retrieval。
- 对比 no RAG / token RAG。

### Day 5：上下文质量分析

学习：

- context precision。
- irrelevant context harm。

任务：

- 分析 top-k 中有多少真正相关 chunk。
- 记录 bad retrieval 导致的失败。

### Day 6：W4 报告

任务：

- 写 `reports/W4_AGENT_RAG.md`。

必须包含：

- no RAG / token RAG / AST RAG 对比。
- token 消耗。
- patch 成功率。
- 失败 case。

### Day 7：W4 收尾

任务：

- 更新 Notion。
- commit。

面试句：

> 我把 RAG 从问答场景接入到 coding agent 的编辑前上下文供给，并用 token 消耗和任务成功率验证它是否真的有帮助。

## 9. W5：AST Guard + Lightweight Harness

时间：2026-06-15 至 2026-06-21

目标：

> 从“Agent 能生成代码”升级到“Agent 生成的代码可以被自动验证”。

### Day 1：Harness 设计

学习：

- SWE-bench harness 思路。
- patch apply。
- pytest validation。

任务：

- 新建 `eval-harness/`。
- 设计 case schema。

case 包含：

```text
issue.md
repo_before/
tests/
expected_behavior.md
run.sh 或 run.ps1
```

### Day 2：构建 5 个 bugfix case

任务：

- case 001-005。
- 覆盖函数 bug、边界条件、session、memory、ast_guard。

### Day 3：构建 5 个 feature case

任务：

- case 006-010。
- 覆盖新增参数、新增辅助函数、新增测试。

### Day 4：自动 apply patch

学习：

- diff/patch。
- subprocess。

任务：

- 实现 `run_case.py`。
- 支持 apply patch。
- 支持失败记录。

### Day 5：集成 AST Guard

任务：

- patch 写入前调用 AST Guard。
- 记录 bad_patch_block_rate。

### Day 6：W5 报告

任务：

- 写 `reports/W5_HARNESS.md`。

必须包含：

- 任务数量。
- patch_apply_rate。
- pytest_pass_rate。
- AST Guard 拦截率。
- 误杀率。

### Day 7：W5 收尾

任务：

- commit。
- 整理失败 case。

面试句：

> 我参考 SWE-bench 的思想做了轻量 harness，让 coding agent 的输出必须通过 patch apply 和 pytest，而不是只看生成文本。

## 10. W6：缓存、日志、监控、压测

时间：2026-06-22 至 2026-06-28

目标：

> 补齐开发岗最看重的生产化能力：性能、监控、日志、故障排查。

### Day 1：结构化日志

学习：

- Python logging。
- request_id / query_id。

任务：

- 为 retrieval service 增加 JSON log。
- 字段包含 query、top_k、latency、error_type。

### Day 2：Prometheus metrics

学习：

- Prometheus Python client。

任务：

- 增加 `/metrics`。
- 指标包括 request count、latency、error count。

### Day 3：Redis cache

学习：

- cache key。
- TTL。
- cache invalidation。

任务：

- 缓存 retrieval result 或 query embedding。
- 记录 cache_hit_rate。

### Day 4：压测脚本

学习：

- QPS。
- P95 / P99。
- error rate。

任务：

- 写 Python async 压测脚本。
- 并发 1/3/5/10。

### Day 5：故障演练

任务：

- 模拟 embedding 失败。
- 模拟 RAGFlow 502。
- 模拟文件不存在。
- 记录排查路径。

### Day 6：W6 报告

任务：

- 写 `reports/W6_OBSERVABILITY.md`。

必须包含：

- QPS。
- P95/P99。
- cache hit rate。
- error rate。
- 故障定位样例。

### Day 7：W6 收尾

任务：

- commit。
- 更新简历指标。

面试句：

> 我不仅实现了 RAG 和 Agent 功能，还补充了日志、metrics、缓存和压测，用 P95/P99、error rate、cache hit rate 评估系统工程质量。

## 11. W7：CodeGraph + 本地模型

时间：2026-06-29 至 2026-07-05

目标：

> 做一个前沿但服务主线的亮点：用 CodeGraph 解决跨文件依赖，用本地模型满足私有部署约束。

### Day 1：CodeGraph schema

学习：

- import graph。
- call graph。
- class/function node。

任务：

- 设计 node / edge schema。

### Day 2：AST 抽取 import graph

任务：

- 抽取 Python import。
- 输出 JSON graph。

### Day 3：AST 抽取 call graph

任务：

- 抽取函数调用关系。
- 支持 class.method。

### Day 4：Graph retrieval 实验

任务：

- 检索到 symbol 后返回邻接节点。
- 对比 AST RAG 与 AST + CodeGraph。

### Day 5：本地模型接入实验

学习：

- Ollama。
- OpenAI-compatible API。
- Qwen/DeepSeek Coder。

任务：

- 记录本地模型 latency、成功率、失败样例。

### Day 6：W7 报告

任务：

- 写 `reports/W7_CODEGRAPH_LOCAL_MODEL.md`。

必须包含：

- graph schema。
- cross-file query 对比。
- 本地模型延迟和限制。

### Day 7：W7 收尾

任务：

- commit。
- 更新最终 README 草稿。

面试句：

> AST chunk 解决单文件函数级定位，CodeGraph 进一步补足跨文件调用关系，让检索结果能覆盖影响范围。

## 12. W8：展示、简历、面试

时间：2026-07-06 至 2026-07-12

目标：

> 把项目从“我本地做过”变成“别人能看懂、能复现、面试能讲清楚”。

### Day 1：项目 README

任务：

- 写最终 README。
- 包含 why、architecture、features、results、reproduce、roadmap。

### Day 2：架构图和指标表

任务：

- 画系统架构图。
- 整理所有指标表。

### Day 3：技术复盘 1

主题：

> 为什么代码 RAG 需要 AST chunk，而不是普通 token chunk？

### Day 4：技术复盘 2

主题：

> 如何评测 Code RAG：从 file_hit 到 symbol_hit 和 MRR。

### Day 5：技术复盘 3

主题：

> Coding Agent 的安全编辑：AST Guard + Harness。

### Day 6：简历和讲稿

任务：

- 更新一页简历。
- 写 3 分钟项目讲稿。
- 准备 10 个面试问答。

### Day 7：最终检查

任务：

- 跑一遍复现命令。
- 检查 GitHub README。
- 检查简历。
- 准备投递。

面试句：

> 这个项目覆盖了 RAG、Agent、安全编辑、自动评测和工程化部署，我用可复现实验和指标证明每一步改动的价值。

## 13. 每周验收标准

每周结束必须满足：

```text
至少 1 份报告
至少 1 个可运行功能
至少 1 组对比指标
至少 1 个失败 case 分析
至少 1 个 commit
至少 1 句面试可讲结论
```

如果某周没有指标，就不算完成。

如果某周没有报告，就不算沉淀。

如果某周没有可运行命令，就不算工程项目。

## 14. Commit 规则

每天最多 1-3 个 commit。

推荐格式：

```text
feat: add fastapi retrieval endpoint
eval: compare ast metadata retrieval metrics
report: summarize w2 ast chunker findings
docs: update codecontext project story
fix: handle ast parse fallback
perf: add redis cache for retrieval
test: add harness cases for session bugs
```

不要提交：

```text
.env
API key
Docker 大体积数据
__pycache__
临时截图原图
模型权重
```

每天结束检查：

```powershell
git status --short
git diff --stat
git log --oneline -3
```

## 15. 每日报告模板

每天复制下面模板到 Notion 或 `docs/notion/YYYY-MM-DD_DAYX.md`。

```markdown
# YYYY-MM-DD Day X

## 今日主线

- 所属周：
- 今日目标：
- 对应项目模块：

## 今日学习概念

- 概念：
- 我自己的理解：
- 和项目的关系：

## 今日实现

- 文件：
- 功能：
- 可运行命令：

## 今日实验

- 实验目的：
- 对比方案：
- 结果：
- 指标：

## 失败 case

- 现象：
- 原因：
- 解决：
- 下次预防：

## 面试可讲结论

> 

## 明日第一步

- 

## Commit

- message：
```

## 16. 面试高频问题准备清单

W8 前必须能回答：

1. 为什么要做本地 Code RAG + Coding Agent？
2. 为什么不用外部 Claude Code / Codex？
3. RAGFlow 和 Mini Claude Code 的边界是什么？
4. 普通 RAG 为什么不适合代码？
5. AST chunker 的 metadata 有哪些字段？
6. 如何评测检索质量？
7. file_hit、content_hit、symbol_hit 的区别是什么？
8. AST Guard 防止了哪些风险？
9. Harness 和普通单元测试有什么区别？
10. 如果本地小模型能力不足，系统如何补足？
11. 如何处理并发编辑冲突？
12. 如何做增量索引？
13. 如何定位 RAGFlow 解析失败？
14. 如何降低 token 成本？
15. 如何做缓存？
16. 如何监控 RAG/Agent 系统？
17. P95/P99 延迟怎么看？
18. 这个项目最有技术含量的点是什么？
19. 如果再做一个月，你会优化什么？
20. 这个项目怎么落地到实验室真实协作？

## 17. 简历最终表达方向

简历不要写成：

```text
使用 RAGFlow、LangChain、FastAPI、Redis、Docker 搭建系统。
```

要写成：

```text
面向实验室私有新闻舆情分析项目，构建本地化 CodeContext-Agent 系统，统一索引代码、论文和实验记录；实现 AST Symbol Chunker，将 Python 代码按函数/类切分并写入 file_path、symbol_name、start_line 等 metadata，在 30 条代码检索评测集中 file_hit@1 从 15/30 提升到 25/30，symbol_hit@1 从 0/22 提升到 11/22。
```

后续补生产化后再加：

```text
将检索能力封装为 FastAPI 服务，接入 Redis 缓存和 Prometheus 指标，通过并发压测记录 QPS、P95/P99、error_rate、cache_hit_rate，完善私有部署场景下的可观测性与故障排查能力。
```

## 18. 当前下一步

从下一次学习开始，进入：

```text
W2 Day 1：W1 复盘与 W2 AST Chunker 设计
```

第一步命令：

```powershell
cd "D:\Desktop\研1\实习准备\agent开发\项目\agentic-rag"
git status --short
git log --oneline -5
```

第一份产出：

```text
reports/W1_REVIEW.md
docs/DESIGN_AST_CHUNKER.md
```

第一句面试目标：

> 我先用 baseline 证明 AST metadata 能显著提升代码检索定位能力，再把这个能力迁移到 RAGFlow 的 chunker hook 中，形成可落地的 Code RAG 二开方案。
