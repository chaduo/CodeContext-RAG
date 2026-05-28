# CodeContext-Agent 面试学习手册

日期：2026-05-25

用途：这份文档不是项目说明书，而是面试前的学习和表达清单。目标是让你能把 CodeContext-Agent 讲成一个有业务背景、有技术取舍、有指标验证、有工程意识的项目。

## 1. 面试官最想听到什么

面试官通常不是想听你堆了多少框架，而是想确认四件事：

```text
1. 你解决的问题是否真实。
2. 你为什么选择这个方案，而不是更简单或更复杂的方案。
3. 你有没有用指标证明效果。
4. 你是否考虑过性能、稳定性、安全和后续扩展。
```

本项目的回答主线：

> 我做的是一个面向实验室私有项目协作的本地化 Code RAG + Coding Agent 系统。业务问题是私有代码、论文和实验记录不能上传外部服务，新同学上手慢，代码检索只能粗粒度命中文件，Agent 修改代码也缺少验证。我的方案是用 RAGFlow 做本地知识库，用 AST Symbol Chunker 在入库阶段把 Python 代码结构化成函数/类级 chunk，减少查询时全仓扫描和大上下文带来的 token 与延迟问题；再把检索结果供给本地 Mini Claude Code，并用 AST Guard 与 Harness 验证 patch 安全性和有效性。

## 2. 三层回答法

以后回答项目问题，尽量按三层讲：

```text
业务层：为什么需要这个系统？
技术层：为什么这样设计？
指标层：怎么证明它有效？
```

例子：

```text
业务层：
实验室项目资料分散，而且代码和实验记录不能直接上传外部服务，新同学需要一个本地入口理解项目。

技术层：
我没有从零造 RAG，而是基于 RAGFlow 做二开。RAGFlow 负责知识库、解析、embedding、检索和 citation；我重点改代码场景薄弱的 AST chunk 和 symbol metadata。

指标层：
我构建了 30 条代码检索 query，对比 token chunk 和 AST metadata。file_hit@1 从 15/30 到 25/30，symbol_hit@1 从 0/22 到 11/22。
```

## 3. 必会问题与回答

### 3.1 你这个项目解决什么实际问题？

回答：

> 解决实验室私有项目协作中的三个问题：第一，代码、论文、README、实验记录分散，新同学上手慢；第二，私有资料不能上传外部云端 Agent，需要本地知识库和本地 Agent；第三，普通代码问答只能粗粒度找到文件，无法定位具体函数，也无法验证 Agent 修改是否真的正确。

追问时补充：

> 所以我把项目定义成本地 Code RAG + Coding Agent，而不是普通问答 demo。RAGFlow 管知识库，AST chunker 提升代码检索粒度，Mini Claude Code 执行本地修改，AST Guard 和 Harness 验证修改安全性。

### 3.2 为什么用 RAGFlow，不自己写 RAG？

回答：

> 因为我的目标不是重复造一套文档管理、解析、embedding、检索、rerank 和 citation 平台。RAGFlow 已经有完整链路，适合作为本地私有知识库底座。我把精力放在代码场景真正薄弱的地方：Python 文件默认按普通文本切块，缺少函数名、类型、行号和 parent class metadata，所以我做 AST Symbol Chunker 二开。

面试关键词：

```text
复用成熟链路
聚焦代码场景痛点
减少无关工程量
保留 citation 和知识库管理能力
```

### 3.3 为什么做 AST chunker？

回答：

> 普通文本 chunk 关注长度，但代码 chunk 更关注结构。一个函数被切断，或者函数名没有进入 metadata，都会影响代码问答和后续自动编辑。AST chunker 可以在入库阶段把 Python 文件切成 class/function/method chunk，并记录 file_path、symbol_name、symbol_type、start_line、end_line。查询时可以直接召回相关 symbol，而不是让 Agent 读取整文件。

指标：

```text
token_only file_hit@1: 15/30
token_only symbol_hit@1: 0/22
ast_metadata file_hit@1: 25/30
ast_metadata symbol_hit@1: 11/22
```

性能角度：

> AST chunker 把结构化工作前移到入库阶段，查询阶段只召回少量相关 symbol，有利于减少 prompt token 和无关上下文。后续我会继续记录 retrieval latency 和 prompt_tokens。

### 3.4 为什么不直接上 LangChain / LlamaIndex / Multi-Agent？

回答：

> 我不是排斥这些框架，而是当前阶段它们不是瓶颈。W1 baseline 证明真正的问题是代码 chunk 缺少结构化 metadata，所以我先用最小方案解决检索粒度和评测闭环。等检索质量稳定后，再考虑 query rewrite、rerank、服务化、缓存和监控。这样每加一个模块都有指标依据，而不是为了技术栈好看。

取舍句：

> 复杂框架只有在解决明确瓶颈时才加入，否则会增加维护成本和解释成本。

### 3.5 你怎么考虑时延和性能？

回答：

> 我把性能拆成三段：入库阶段、检索阶段、Agent 执行阶段。入库阶段 AST parse 会增加一点解析成本，但这是离线或低频成本；收益是查询阶段能召回更小、更准的 symbol chunk，减少 prompt tokens。检索阶段后续会记录 retrieval latency、top-k latency 和 rerank latency。Agent 阶段会对比 no RAG、token RAG、AST RAG 的 prompt_tokens、patch latency 和 pytest_pass_rate。W6 会加入 Redis 缓存、Prometheus 指标和小规模并发压测。

可以主动补：

```text
短期指标：file_hit、symbol_hit、prompt_tokens
中期指标：P50/P95 retrieval latency、error rate
后期指标：cache_hit_rate、concurrent_success_rate
```

### 3.6 为什么 metadata 先写进 content_with_weight，而不是改索引 schema？

回答：

> 这是一个二开风险取舍。直接改 RAGFlow 的索引 schema 可能影响 Elasticsearch/Infinity 字段映射和历史数据兼容。W2 的目标是先验证 AST chunker 是否能进入原有链路，所以我先把 File、Symbol、Type、Lines 写入 content_with_weight，复用原来的 tokenize、embedding、indexing 和 citation 流程。等验证收益稳定后，再考虑把 symbol_name 做成真正的 kwd 字段。

关键词：

```text
最小侵入
可回退
兼容原链路
先验证收益，再升级 schema
```

### 3.7 fallback 怎么设计？

回答：

> 只有 `.py` 文件且 `code_ast_chunk` 开启时才走 AST chunker。语法错误、空 symbol 文件或异常情况会回退到 RAGFlow 默认 `TxtParser -> naive_merge -> tokenize_chunks`。这样非 Python 文件不受影响，坏语法文件也不会让整个入库任务失败。

验证结果：

```text
valid_python_ast_chunks: 3/3
chunk_dict_generation: pass
syntax_error_fallback: pass
```

### 3.8 你怎么证明 Agent 真的变好了？

回答：

> 不能只看回答像不像，要看编码任务是否真的完成。我计划做四组对比：Mini Claude Code only、token RAG、AST RAG、AST RAG + Guard + Harness。指标包括 prompt_tokens、context precision、patch_apply_rate、pytest_pass_rate、bad_patch_block_rate、false_kill_rate 和 patch_latency。最终目标是证明 AST RAG 提供更准上下文，Guard 和 Harness 让修改更安全可验证。

### 3.9 项目最大的风险是什么？

回答：

> 第一是跨文件问题，单个 AST chunk 不一定覆盖完整调用链，后续需要 CodeGraph 建模 import、call、class 关系。第二是本地模型能力不足，所以要靠更短更准的上下文、明确任务拆解和测试 harness 补足。第三是生产化问题，包括增量索引、缓存、并发、日志和权限边界，这些会在 W6/W7 加入。

## 4. 每周面试学习重点

| 周次 | 学会回答的问题 | 对应产物 |
| --- | --- | --- |
| W2 | 为什么代码 RAG 需要 AST chunk？为什么最小侵入接入 RAGFlow？ | `DESIGN_AST_CHUNKER.md`、`W2_AST_CHUNKER.md` |
| W3 | 如何把脚本变成服务？API 延迟和错误怎么记录？ | FastAPI `/retrieve`、API latency |
| W4 | RAG 上下文如何注入 Agent？no RAG/token RAG/AST RAG 有什么差异？ | Agent RAG 对比 |
| W5 | 为什么 Agent patch 需要 Guard + Harness？ | 本地 coding tasks、pytest pass |
| W6 | 如何做缓存、监控、压测和故障排查？ | Redis、Prometheus、P95/P99 |
| W7 | 跨文件依赖和本地模型怎么处理？ | CodeGraph、本地模型实验 |
| W8 | 如何讲成完整项目？ | README、简历、3 分钟讲稿 |

## 5. 每天取舍卡模板

每天复盘时补下面这段：

```text
业务问题：

为什么不用更简单方案：

为什么不用更复杂方案：

本方案收益：

本方案代价：

指标或验证方式：

面试回答：
```

W2 Day 1 示例：

```text
业务问题：
代码问答需要定位函数/类，而不是只找到文件。

为什么不用更简单方案：
普通 token chunk 没有 symbol metadata，symbol_hit@1 为 0/22。

为什么不用更复杂方案：
暂时不改索引 schema、不接复杂框架，避免二开风险扩大。

本方案收益：
Python 文件按 AST 输出 class/function/method chunk，直接复用 RAGFlow tokenize 和 embedding 链路。

本方案代价：
metadata 先写在 content_with_weight 中，后续如果要 metadata filter，还需要升级 schema。

指标或验证方式：
valid_python_ast_chunks 3/3，syntax_error_fallback pass。

面试回答：
我先用最小侵入方式验证 AST chunker 能进入 RAGFlow 原链路，避免为了结构化字段过早改 schema。
```

## 6. 三分钟项目讲稿骨架

```text
第一段：业务场景
我做的是面向实验室私有项目协作的本地化 Code RAG + Coding Agent。痛点是代码、论文、实验记录分散，私有资料不能上传外部服务，新同学上手慢，Agent 修改代码缺少验证。

第二段：系统设计
系统分成知识库层、代码结构化层、Agent 执行层和验证层。RAGFlow 负责本地知识库和检索，AST Symbol Chunker 把 Python 代码切到函数/类级别，Mini Claude Code 基于检索上下文执行编码任务，AST Guard 和 Harness 负责安全检查和测试验证。

第三段：技术取舍
我没有从零造 RAG，也没有一开始堆很多 Agent 框架，而是先定位代码 RAG 的核心瓶颈：普通文本 chunk 缺少 symbol metadata。于是我在 RAGFlow 的 naive.chunk 中做最小侵入 hook，Python 文件走 AST，坏语法回退默认 TxtParser。

第四段：指标结果
我构建了 30 条代码检索 query。token chunk 的 file_hit@1 是 15/30，symbol_hit@1 是 0/22；AST metadata 的 file_hit@1 提升到 25/30，symbol_hit@1 提升到 11/22。容器内验证 RAGFlow AST hook 能生成 chunk dict，fallback 也通过。

第五段：后续工程化
后续会把检索服务化，记录 latency、error rate、prompt_tokens，再加入 Redis 缓存、Prometheus 监控、小规模并发压测，以及 Harness 验证 Agent patch 是否真的通过测试。
```

## 7. 当前最该背熟的 5 句话

1. `这个项目不是普通 RAG demo，而是围绕实验室私有项目协作做的本地 Code RAG + Coding Agent。`
2. `我没有从零造 RAG，而是复用 RAGFlow 的知识库链路，把二开重点放在代码场景真正薄弱的 AST chunk 和 symbol metadata。`
3. `AST chunker 的价值是把结构化工作前移到入库阶段，查询时召回更短、更准的函数/类 chunk，减少 Agent 的无关上下文。`
4. `我用 file_hit、symbol_hit 和 MRR 评估代码检索，不只看回答是否像。`
5. `每个新模块都要能解释它对准确率、时延、成本、稳定性或可维护性的影响，否则先不加入主线。`
