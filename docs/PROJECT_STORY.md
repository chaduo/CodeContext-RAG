# CodeContext-Agent 项目主线

日期：2026-05-24

这份文档是后续学习、开发、简历和面试叙事的“主线锚点”。以后每天推进任务时，都优先检查当前任务是否服务于这条主线。

## 1. 一句话定位

CodeContext-Agent 是一个面向实验室私有项目协作的本地化 Code RAG + Coding Agent 系统，解决私有项目资料分散、新同学上手慢、代码检索粒度粗、Agent 修改代码不可验证的问题。

它用 RAGFlow 管理私有代码、论文、README、实验记录和会议笔记，用 AST Symbol Chunker 把代码从文件级检索提升到函数/类级定位，用 Mini Claude Code 执行本地编码任务，并用 AST Guard 和 Harness 保证自动修改代码的安全性与可评测性。

这个项目的核心不是“把很多新框架串起来”，而是围绕一个真实约束做技术取舍：

```text
私有资料不能上传外部服务
  -> 需要本地知识库和本地 Agent

项目资料分散、代码仓库变大
  -> 需要统一检索入口和可追溯 citation

代码检索不能只命中文件
  -> 需要 AST symbol-level chunk

Agent 不能每次整仓扫描或塞大上下文
  -> 需要在入库阶段做结构化，查询时只召回少量相关 chunk

自动改代码不能只看生成结果
  -> 需要 Guard + Harness 验证 patch 是否安全且真的通过测试
```

## 2. 真实应用场景

项目来自实验室私有项目协作需求。实验室项目包含新闻舆情分析相关代码、数据处理流程、实验记录、论文阅读笔记和阶段性结论，这些内容具有一定保密性，不能直接上传到外部 coding agent 或云端知识库。

同时，项目资料分散在多个位置：

- 代码仓库：核心模块、工具函数、测试文件。
- 文档资料：README、设计文档、运行说明。
- 论文资料：领域论文、方法笔记、阅读顺序。
- 实验记录：参数、指标、失败 case、会议结论。

新同学进入项目时，经常会遇到三个问题：

- 不知道先读哪些论文和文档。
- 不知道代码中每个模块负责什么。
- 不知道当前项目进度、实验结论和下一步任务。

因此，本项目的第一层目标是构建一个本地知识库，让新同学可以快速问：

- 这个项目当前做到哪一步？
- 哪些论文适合先读？
- 代码主流程在哪里？
- 某个函数或模块负责什么？
- 之前实验失败的原因是什么？

第二层目标是把知识库与本地 coding agent 结合起来，让 Agent 在不泄露私有代码和数据的前提下，辅助完成代码阅读、修改、测试和复盘。

## 3. 业务约束与技术取舍

本项目先定义业务约束，再选择技术方案。

| 业务/工程约束 | 直接问题 | 技术取舍 |
| --- | --- | --- |
| 私有代码和实验记录不能上传外部服务 | 不能依赖完全外部化的云端 coding agent | RAGFlow 本地部署 + 本地 Agent runtime |
| 新同学需要快速理解项目 | 资料分散在代码、论文、README、实验记录里 | 用 RAGFlow 作为统一知识库入口 |
| 代码库增大后不能每次整仓扫描 | token 消耗和响应时延不可控 | 入库阶段做 AST chunk，查询阶段只召回 top-k symbol |
| 普通文本 chunk 容易切断函数 | 检索结果无法定位到具体函数/类 | Python AST Symbol Chunker |
| 二开 RAGFlow 不能破坏默认链路 | 非 Python 文件、坏语法文件仍要可解析 | 只对 `.py` 开启 AST hook，失败回退 TxtParser |
| 不想过早引入太多框架 | 学习和维护成本高，难以解释 ROI | 先用自建 eval 和最小 hook 证明收益，再决定是否加 reranker/cache |
| Agent patch 可能误删或覆盖文件 | 自动修改有安全风险 | AST Guard 做语法、mtime、结构 diff 检查 |
| demo 不能只看回答像不像 | 面试需要可复现实验数据 | file_hit、symbol_hit、MRR、pytest_pass、latency 等指标 |

当前主线判断标准：

```text
每加入一个模块，都要能回答：
1. 它解决哪个业务问题？
2. 它相比更简单方案带来什么收益？
3. 它对准确率、时延、成本、稳定性或可维护性有什么影响？
4. 有没有指标证明？
```

## 4. 为什么需要 RAGFlow

RAGFlow 在这个系统中不是玩具问答界面，而是本地私有知识库和上下文供给层。

它负责：

- 文档上传和管理。
- 文档解析和切块。
- embedding 和向量索引。
- query 检索。
- rerank。
- context 拼接。
- citation 引用追踪。

普通 Mini Claude Code 可以读文件和写代码，但它没有长期、结构化、可查询的项目知识库。项目变大以后，让 Agent 每次都靠文件搜索和整文件读取，会带来几个问题：

- token 消耗大。
- 上下文容易塞入无关内容。
- 新同学无法通过统一入口理解项目。
- 论文、实验记录和代码之间缺少统一索引。
- 回答缺少稳定 citation，难以追溯来源。

所以 RAGFlow 的角色是：

> 先把私有知识和代码上下文管理好，再把高质量上下文供给给 Agent。

技术取舍：

> 不从零写一整套 RAG 平台，是因为 RAGFlow 已经提供文档管理、解析、embedding、检索、rerank 和 citation 链路。我的二开重点放在代码场景真正薄弱的 chunk 粒度、metadata 和评测上。

## 5. 为什么需要 Mini Claude Code

Mini Claude Code 在这个系统中是本地 Agent runtime。

它负责：

- 调用工具读取代码。
- 生成代码或 patch。
- 执行命令和测试。
- 管理对话上下文。
- 支持本地或私有模型接入。

不直接使用 Claude Code / Codex 的核心原因不是“它们不好”，而是实验室场景有两个约束：

- 私有代码、数据和实验记录不能直接上传外部服务。
- 需要可控、可观测、可二开的 Agent runtime，而不是完全黑盒的产品。

Mini Claude Code 的价值是让我们可以研究和控制 Agent 内部机制：

- tool call 如何进入下一轮上下文。
- 什么时候压缩上下文。
- 如何接入本地模型。
- 如何加入安全编辑检查。
- 如何用 harness 评测 patch 是否真的有效。

技术取舍：

> 不直接追求复杂 Multi-Agent，而是先把单 Agent 的上下文来源、安全检查和测试验证做扎实。否则系统看起来复杂，但无法证明代码修改是否真的正确。

## 6. RAGFlow 和 Mini Claude Code 的边界

RAGFlow 和 Mini Claude Code 不是重复关系，而是上下游关系。

| 模块 | 角色 | 解决的问题 |
| --- | --- | --- |
| RAGFlow | 知识库层 | 管理代码、论文、文档、实验记录，提供可引用的检索上下文 |
| AST Chunker | 代码结构化切块层 | 把 Python 代码从文件级切块提升到函数/类级切块 |
| Mini Claude Code | Agent 执行层 | 基于上下文读写代码、调用工具、运行命令 |
| AST Guard | 安全编辑层 | 拦截语法错误、关键结构丢失、mtime 冲突 |
| Harness | 评测验证层 | 应用 patch 后运行测试，判断任务是否真的完成 |
| CodeGraph | 代码关系层 | 建模 import、call、class、dependency，补足普通 RAG 不懂代码关系的问题 |

主线闭环：

```text
私有代码/论文/实验记录
  -> RAGFlow 本地知识库
  -> AST Symbol Chunker 提升代码检索粒度
  -> Retrieval / Rerank 找到相关上下文
  -> Mini Claude Code 基于上下文生成代码或 patch
  -> AST Guard 做编辑前安全检查
  -> Harness 跑测试验证 patch
  -> 报告指标和失败 case
```

## 7. 当前已经验证的指标

### 7.1 上下文压缩

Context Manager 实验结果：

```text
no_compression: 48355 tokens
budget_only: 18550 tokens, saved 61.64%
budget_plus_stale_snip: 1963 tokens, saved 95.94%
key_fact_retention: 4/5
```

可讲结论：

> 对本地小模型或成本敏感场景，不能只依赖更大上下文窗口，需要通过预算控制和过期内容裁剪减少 token 消耗，这也是降低推理延迟和成本的第一层优化。

### 7.2 AST Guard

AST Guard 实验结果：

```text
bad patch blocked: 10/10
good patch accepted: 10/10
bad block rate: 100.0%
good false kill rate: 0.0%
```

安全检查包括：

- `mtime` 校验：文件被外部修改时拒绝继续编辑。
- 语法检查：`ast.parse + compile`。
- 关键结构 diff：原有顶层函数和类不能凭空消失。

可讲结论：

> Coding Agent 不能只追求能写代码，还要有编辑前安全闸门，防止误删核心结构或覆盖用户修改。

### 7.3 AST Metadata Retrieval

RAG baseline 的 30 条代码检索评测结果：

```text
token_only:
file_hit@1: 15/30
file_hit@3: 21/30
symbol_hit@1: 0/22
symbol_hit@3: 0/22
symbol_mrr: 0.0

ast_metadata:
file_hit@1: 25/30
file_hit@3: 26/30
symbol_hit@1: 11/22
symbol_hit@3: 14/22
symbol_mrr: 0.553
```

可讲结论：

> 普通 token chunk 可以粗略命中文件，但无法结构化返回函数/类；AST metadata 让代码 RAG 从文件级检索推进到 symbol 级定位，同时减少后续 Agent 需要读取的大段无关上下文。

### 7.4 RAGFlow AST Chunker 接入验证

当前已经在 RAGFlow `rag/app/naive.py::chunk` 中验证最小接入：

```text
.py file
  -> code_ast_chunk hook
  -> _python_ast_symbol_chunks()
  -> tokenize_chunks()
  -> 原有 embedding / indexing 链路
```

容器内验证结果：

```text
valid_python_ast_chunks: 3/3
chunk_dict_generation: pass
syntax_error_fallback: pass
```

可讲结论：

> 我没有大改 RAGFlow schema，而是先把 `File/Symbol/Type/Lines` 写入 `content_with_weight`，复用原有 tokenize、embedding 和索引链路。这样最小侵入、可回退，适合作为生产系统二开的第一步。

## 8. 后续如何证明对 Mini Claude Code 有提升

后续评测不能只看“回答像不像”，要看 Agent 编码任务是否真的更稳。

计划做四组对比：

| 方案 | 上下文来源 | 安全机制 | 验证方式 |
| --- | --- | --- | --- |
| A. Mini Claude Code only | Agent 自己搜索和读文件 | 无 Guard | 手动检查或 pytest |
| B. Mini Claude Code + token RAG | 普通 token chunk top-k | 无 Guard | pytest |
| C. Mini Claude Code + AST RAG | 函数/类级 symbol chunk top-k | 无 Guard | pytest |
| D. Mini Claude Code + AST RAG + Guard + Harness | 结构化上下文 | AST Guard | 自动 harness pass/fail |

核心指标：

- prompt tokens：输入 token 是否减少。
- context precision：top-k 里相关代码比例。
- file_hit@k：是否命中文件。
- symbol_hit@k：是否命中函数/类。
- patch_apply_rate：patch 是否能应用。
- pytest_pass_rate：测试是否通过。
- bad_patch_block_rate：坏 patch 是否被拦截。
- false_kill_rate：好 patch 是否被误杀。
- latency：单次任务耗时。
- concurrent_success_rate：并发任务下的成功率。

## 9. 性能、时延与成本指标

后续不是为了堆框架，而是围绕这些指标优化：

| 指标 | 为什么重要 | 当前/后续验证方式 |
| --- | --- | --- |
| `file_hit@k` | 是否找到正确文件 | W1/W2 retrieval eval |
| `symbol_hit@k` | 是否定位到正确函数/类 | AST metadata eval |
| `file_mrr / symbol_mrr` | 正确结果是否排在前面 | retrieval eval |
| `prompt_tokens` | 影响本地模型延迟和成本 | no RAG/token RAG/AST RAG 对比 |
| `retrieval_latency` | 用户问答响应是否可接受 | W3 API 记录 P50/P95 |
| `embedding_latency` | 入库和增量索引瓶颈 | W6 观测 |
| `patch_latency` | Agent 修改任务耗时 | W4/W5 记录 |
| `pytest_pass_rate` | patch 是否真的有效 | Harness |
| `cache_hit_rate` | 缓存是否降低重复查询成本 | W6 Redis 实验 |
| `concurrent_success_rate` | 多人使用时是否稳定 | 小规模并发压测 |

优先级：

```text
先提升检索质量和可验证性
  -> 再服务化记录 latency
  -> 再引入缓存、并发和监控
```

原因：

> 如果检索结果本身不准，过早优化 QPS 或引入复杂框架没有意义。先证明 AST chunker 带来质量收益，再优化延迟和吞吐。

## 10. 真实工程问题清单

这些问题比单纯堆新技术更适合面试展示。

### 10.1 增量索引

问题：代码和文档每天都会变，知识库不能每次全量重建。

后续方向：

- 根据文件 mtime/hash 判断是否变更。
- 只删除并重建变更文件对应 chunk。
- 记录 chunk_id 与 source file 的映射。

### 10.2 并发编辑冲突

问题：人和 Agent，或多个 Agent 同时修改同一文件时，可能互相覆盖。

后续方向：

- 保留 read_mtime。
- 写入前再次检查 mtime。
- 引入文件级锁或 patch apply 检查。
- 冲突时返回 diff，而不是直接写入。

### 10.3 权限和隐私边界

问题：知识库和 Agent 不能随便读取所有文件，尤其是密钥、原始数据、隐私样本。

后续方向：

- ignore rules。
- path allowlist/denylist。
- secret scan。
- 文档级权限 metadata。

### 10.4 引用可追溯

问题：回答必须能追溯到文件、函数、行号，否则很难用于工程协作。

后续方向：

- citation 包含 `file_path`、`symbol_name`、`start_line`、`end_line`。
- Agent 修改代码前必须列出引用来源。
- 报告中记录每次回答的 evidence。

### 10.5 跨文件依赖

问题：单个函数 chunk 不知道调用链和影响范围。

后续方向：

- 引入 CodeGraph。
- 建模 import graph、call graph、class inheritance。
- 检索时同时返回 symbol chunk 和邻接节点。

### 10.6 本地小模型能力不足

问题：本地部署模型受显存、上下文窗口、推理能力限制，不能只靠模型“硬想”。

后续方向：

- 更高质量的检索上下文。
- 更短的 prompt。
- 更明确的任务拆解。
- 更强的测试 harness。
- 选择更适合工具调用的本地模型，如 Qwen Coder、DeepSeek Coder、Hermes 类 tool-calling 模型。

### 10.7 并发和延迟

问题：真实系统中不只是一个人问一个问题，还要考虑多人并发、embedding 队列和 Agent 执行耗时。

后续方向：

- 记录 query latency。
- 记录 embedding latency。
- 记录 rerank latency。
- 记录 Agent patch latency。
- 小规模并发压测：1/3/5 并发请求。

## 11. W2-W8 技术路线调整

### W2：RAGFlow AST Chunker 二开

目标：

- 找到 RAGFlow chunker hook。
- 接入 Python AST chunker。
- metadata 写入 `file_path / symbol_name / symbol_type / start_line / end_line / parent_class`。
- 复用 30 条 eval set 对比默认 chunker 与 AST chunker。

### W3：Code RAG 质量增强

目标：

- 加入 metadata filter。
- 对比 hybrid search。
- 尝试 reranker。
- 记录 RAG failure cases。

暂不追求复杂 UI。

### W4：Mini Claude Code 接 RAG 上下文

目标：

- 让 Agent 在编辑前先检索相关代码和文档。
- 对比无 RAG、token RAG、AST RAG 的 token 消耗和任务成功率。

### W5：AST Guard + Lightweight Harness

目标：

- 构建 10-20 个本地 coding tasks。
- 每个 task 包含 issue、初始代码、测试、期望结果。
- Agent 生成 patch 后自动 apply patch + run pytest。

这一步对标 SWE-bench harness 思路，但先做轻量版。

### W6：CodeGraph 增强

目标：

- 从 Python AST 中抽取 import、call、class/function 关系。
- 查询时返回相关 symbol 的邻接上下文。
- 对比 AST RAG 与 AST + CodeGraph RAG。

### W7：本地模型与工程化压测

目标：

- 接本地 Qwen/DeepSeek/Hermes 类模型。
- 记录延迟、token、成功率。
- 小规模并发压测。

### W8：简历、博客、展示

目标：

- 项目 README。
- 2-3 篇技术复盘。
- 指标表格。
- demo 截图或视频。
- 简历项目描述定稿。

## 12. 面试可讲版本

简短版：

> 我做的是一个面向实验室私有项目协作的本地化 CodeContext-Agent。业务问题是私有代码、论文和实验记录不能上传外部服务，新同学上手慢，Agent 修改代码也缺少验证。我的方案是用 RAGFlow 做本地知识库，用 Python AST Symbol Chunker 在入库阶段把代码切成函数/类级 chunk，减少查询时读取整文件带来的 token 和延迟问题；再把检索结果供给本地 Mini Claude Code，并用 AST Guard 和 Harness 验证 patch 安全性。评测上，我构建了 30 条代码检索 query，对比 token chunk 和 AST metadata，file_hit@1 从 15/30 提升到 25/30，symbol_hit@1 从 0/22 提升到 11/22。技术选型上我没有堆复杂框架，而是先用最小 RAGFlow hook 验证准确率收益，再逐步补 API latency、cache、并发和监控指标。

扩展版可以继续讲：

- 为什么不用外部 Claude Code/Codex。
- RAGFlow 和 Mini Claude Code 的分工。
- 为什么代码 RAG 需要 AST chunk。
- 如何设计评测指标。
- 为什么不一开始引入很多框架。
- AST chunker 对 token、延迟和上下文精度的影响。
- 本地小模型能力不足时如何用检索和测试闭环补足。
- 后续如何引入 CodeGraph 建模跨文件依赖。

## 13. 每天执行时必须回看

每天开始前检查：

```text
今天任务是否服务于私有项目协作场景？
今天是否产出一个可运行功能？
今天是否有可复现实验或指标？
今天是否记录了技术取舍和性能/时延影响？
今天是否更新报告/Notion？
今天是否能形成一句面试可讲结论？
今天是否需要 commit？
```

如果某项新技术不能服务于上述主线，就先不做。
