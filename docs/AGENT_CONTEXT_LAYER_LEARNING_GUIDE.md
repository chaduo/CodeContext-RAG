# Agent Context Layer 学习指南

这份文档只讲 AST Chunker 之后新增的内容。你已经理解了 AST Chunker 接入 RAGFlow 以前的部分，所以这里重点回答三个问题：

1. 这次新增的东西里，哪些必须真正搞懂。
2. 每个模块背后的理论逻辑是什么。
3. 现在如何用实验结果讲清楚这个项目的价值。

## 一句话项目定位

这个项目现在不应该被讲成“给代码做 RAG”，而应该被讲成：

> 面向私有科研代码仓库的本地 Agent Context Layer：在 Mini Claude 这类本地 Agent 修改代码前，先从论文笔记、实验记录、历史 issue 和 AST code symbol 中构造任务上下文，再通过 AST Guard、测试 harness 和 fallback 机制提高小模型代码修改的可靠性。

关键词是：

- 私有科研项目
- 本地小模型
- 文档和代码混合检索
- 函数级定位
- 上下文供给
- 安全修改与评测闭环

## 必须搞懂的 7 件事

### 1. RAG 在这里不是替代 grep

Mini Claude 本身会 `grep`、`read_file`，所以不能说“没有 RAG 就找不到代码”。这个说法太弱，也容易被反驳。

更准确的说法是：

> grep 适合已知关键词的精确搜索，但它不知道历史实验记录、论文背景、会议结论和历史 issue 里定义过的业务约束。RAG 的价值不是替代 grep，而是在 Agent 开始规划和修改前，把“代码之外的任务背景”和“更准的候选 symbol”提前整理成上下文。

例子：

用户只说：

```text
空标题新闻样本不要丢，情感分析输入要有 fallback。
```

grep 可能只能搜到 `title`、`sentiment` 这些词，但不知道历史实验记录里规定过：

```text
title 为空时使用 body[:80]
title 和 body 都为空时使用 unknown
不要过滤掉空标题样本
```

这类信息不是代码结构本身，而是项目知识。

### 2. doc_rag、ast_rag、doc_rag_plus_ast 的区别

这三个模式是当前项目最核心的对照实验。

| 模式 | 能拿到什么 | 缺什么 | 当前结果 |
| --- | --- | --- | --- |
| `doc_rag` | 历史 issue、实验记录、论文笔记等文档约束 | 不知道具体要改哪个函数 | 0/4 |
| `ast_rag` | 目标文件、函数名、函数级代码片段 | 不知道历史业务约束 | 3/4 |
| `doc_rag_plus_ast` | 文档约束 + 目标 symbol | 同时解决“改什么”和“怎么改” | 4/4 |

你必须能讲清楚：

```text
doc_rag 解决“需求约束从哪里来”
ast_rag 解决“代码位置在哪里”
doc_rag_plus_ast 解决“带着约束去改正确的函数”
```

### 3. ContextPack 是给 Agent 的任务输入层

新增的 `agent-lab/build_context_pack.py` 会把检索结果整理成 Markdown 上下文包。

它不是随便拼接文本，而是把任务相关信息整理成 Agent 更容易消费的结构：

```text
任务描述
相关知识文档
相关代码 symbol
关键约束
建议修改位置
```

你可以把 ContextPack 理解成：

> 在 Agent 开始调用工具之前，提前准备好的一份“任务 briefing”。

为什么不用直接把检索片段都塞给模型？

因为本地小模型上下文窗口和规划能力有限，原始片段越杂，越容易出现：

- 忽略关键约束
- 改错文件
- 只读文件不修改
- 重命名函数
- 输出看似合理但测试失败的代码

ContextPack 的价值是把上下文变得更短、更结构化、更接近代码修改任务。

### 4. AST Guard 和 unittest 的分工不同

`eval-harness/ast_guard.py` 只做结构安全检查，不负责证明业务逻辑正确。

它能检查：

- 新代码是否能被 Python AST parse
- 是否有语法错误
- 原来的顶层函数/类是否被误删

它不能检查：

- 业务逻辑是否正确
- 边界条件是否满足
- 是否符合历史实验记录

所以现在的链路是：

```text
生成 patch
  -> AST Guard 检查语法和结构
  -> unittest 检查行为
```

必须记住这句话：

> AST Guard 负责挡掉明显危险的结构性错误，测试 harness 才是最终行为验收。

### 5. 真实评测里 Mini Claude 失败反而有价值

最新正式跑出来的结果是：

```text
OpenAI-compatible 直连 qwen: 通过
Ollama native 直连 qwen: 通过
Mini Claude 真 Agent: 只调用 read_file，没有继续 edit_file
fallback 接管后通过测试
```

这说明一个关键事实：

> 小模型直接生成一个小 patch 可能成功，但放进真实 Agent runtime 后，不一定能稳定完成工具调用链路。

这正是本项目要解决的问题：

- 不只是“模型会不会写代码”
- 而是“本地小模型 Agent 能不能可靠地读、改、测、修”

Mini Claude 这次的问题是典型的小模型 Agent 行为问题：

```text
读了文件
理解了部分任务
但没有继续调用 edit_file
```

因此 fallback、repair loop、AST Guard、harness 都有存在价值。

### 6. 评测指标不是只看 pass/fail

当前项目已经有两层指标。

第一层是上下文检索指标：

| 指标 | 含义 |
| --- | --- |
| `doc_recall` | 预期知识文档是否被召回 |
| `symbol_recall` | 预期代码 symbol 是否被召回 |
| `constraint_recall` | 关键业务约束是否出现在上下文中 |
| `all_context_requirements_met` | 文档、symbol、约束是否同时满足 |

第二层是端到端执行指标：

| 指标 | 含义 |
| --- | --- |
| `tests_ok` | 最终测试是否通过 |
| `guard_ok` | AST Guard 是否接受 patch |
| `agent_tests_ok` | Mini Claude 自己修改后测试是否通过 |
| `fallback_applied` | 是否触发兜底 |
| `fallback_tests_ok` | 兜底后测试是否通过 |
| `tool_call_count` | Agent 实际调用了多少工具 |
| `tokens_used` | Mini Claude 消耗 token 数 |
| `latency_ms` | 调用耗时 |

你需要理解：

> 检索指标解释“上下文有没有给对”，端到端指标解释“Agent 有没有把事情做成”。

### 7. 知识库管理不是手动乱传文件

你之前问得很关键：如果知识库内容也是本地代码传进去，那是不是很不现实？

正确的设计不是“人工筛一堆核心代码上传”，而是：

```text
代码 symbol 由 AST Chunker / CodeGraph 自动索引
知识文档由项目协作流程自然产生
每条知识带 metadata、tags、source_type、linked_symbols
检索时先按项目、权限、类型过滤，再做语义召回
```

也就是说，知识库管理应该管理的是：

- 历史 issue
- 实验记录
- 论文笔记
- README / design doc
- 会议纪要
- 和代码 symbol 的关联关系

不是让人手动复制大量代码。

## 新增文件和你需要知道的程度

### 必须读懂

| 文件 | 你需要懂什么 |
| --- | --- |
| `agent-lab/run_agent_task.py` | 六种模式的对照实验如何生成 patch、跑 AST Guard、跑 unittest |
| `agent-lab/build_context_pack.py` | 如何把文档和 AST symbol 整理成 Agent 可读上下文 |
| `agent-lab/eval_context_pack.py` | doc/symbol/constraint recall 指标怎么算 |
| `agent-lab/run_full_eval.py` | 如何一键跑完整评测链路 |
| `agent-lab/run_mini_claude_context_eval.py` | Mini Claude 真 Agent 如何接收 ContextPack、失败后如何 fallback |
| `agent-lab/ingest_knowledge.py` | 如何把本地知识文档入库为 manifest，并提取 tags、constraints、linked_symbols |
| `agent-lab/eval_knowledge_qa.py` | 如何验证知识库 manifest、hash、文档召回、约束召回和 symbol 关联 |
| `eval-harness/cases/case_004_empty_title_sentiment/` | 当前最真实、最值得讲的业务 case |

### 需要会用，但不必深挖

| 文件 | 暂时理解到什么程度就够 |
| --- | --- |
| `agent-lab/run_openai_context_eval.py` | 用 OpenAI-compatible `/v1` 直连 Ollama 做 patch 生成 |
| `agent-lab/run_ollama_context_eval.py` | 用 Ollama 原生 `/api/chat` 做 patch 生成 |
| `reports/*.json` | 评测输出，不是核心逻辑 |
| Mini Claude 的 `agent/__main__.py` | 只需要知道新增了 `--context-pack-file` 参数 |

### 目前还没真正完成的

这些不要误讲成已经完成：

- RAGFlow 后台的自动知识库管理
- knowledge manifest 生命周期管理
- 权限过滤
- 增量索引大 repo
- 多人并发审计
- Guard-driven retry / repair loop

当前已经完成的是：

- 本地 deterministic harness
- doc + AST 混合上下文构造
- 上下文检索指标
- Ollama 真实模型调用
- Mini Claude ContextPack 接入
- Agent 失败后的 fallback 兜底

## 理论知识补课

### 为什么 token chunk 不适合代码修改

普通 token chunk 按长度切分文本，适合一般文档，但对代码有问题：

- 可能把一个函数切断
- 可能丢失函数名、类名、调用关系
- 可能把 import、定义和使用分开
- 模型拿到的是碎片，不知道这个片段在项目结构中的位置

代码修改通常需要的是：

```text
文件路径
函数名
函数完整内容
类/函数边界
调用关系
测试入口
```

所以 AST chunk 更适合代码任务。

### 为什么 AST chunk 仍然不够

AST chunk 只理解代码结构，不理解项目历史。

它可以告诉你：

```text
应该改 sentiment_pipeline.py::build_sentiment_input
```

但它不知道：

```text
历史实验记录要求 body[:80]
不能 drop 空标题样本
空内容要返回 unknown
```

所以代码修改任务需要两类上下文：

```text
代码结构上下文：由 AST / CodeGraph 提供
业务知识上下文：由 RAGFlow / docs / issue 提供
```

### 为什么小模型更需要 ContextPack

大模型可以更好地：

- 长上下文阅读
- 自主规划
- 多轮工具调用
- 从噪声中找重点

本地 7B 小模型通常更容易：

- 只执行第一步工具调用
- 忽略复杂指令
- 改错 symbol
- 输出格式不稳定
- 忘记测试

所以小模型需要更强的工程支架：

```text
短而结构化的 ContextPack
明确目标函数
明确禁止重命名
明确测试命令
失败检测
fallback 或 retry
```

### 为什么要做对照实验

如果只展示 `doc_rag_plus_ast` 成功，别人会问：

```text
是不是 grep 也能做到？
是不是普通 RAG 也能做到？
是不是不加 AST 也能做到？
```

所以要保留这些模式：

```text
no_rag
grep_agent
token_rag
ast_rag
doc_rag
doc_rag_plus_ast
```

它们的意义不是为了做复杂，而是为了证明：

```text
只靠 grep 不够
只靠文档不够
只靠 AST 也不够
文档约束 + 函数级定位一起才稳定
```

## 当前正式实验结果怎么讲

最新结果可以这样讲：

```text
在 4 个代码修改 case 上，no_rag 为 0/4，grep_agent 为 2/4，
token_rag 为 0/4，ast_rag 为 3/4，而 doc_rag_plus_ast 达到 4/4。

在 case_004_empty_title_sentiment 中，doc_rag 能召回历史 issue 和实验记录，
但不能定位目标函数；ast_rag 能定位 build_sentiment_input，但缺少 body[:80]
和 unknown 等历史约束。doc_rag_plus_ast 同时召回文档约束和目标 symbol，
因此通过 AST Guard 和 unittest。

真实模型评测中，qwen2.5-coder:7b 通过 Ollama / OpenAI-compatible 接口
可以生成正确 patch；但接入 Mini Claude Agent runtime 后，小模型只调用
read_file，没有继续 edit_file。系统通过 harness 检测失败，并用 fallback
应用受 AST Guard 保护的 patch，最终测试通过。
```

这段就是你当前项目最核心的讲法。

## 你现在最该掌握的运行命令

离线全套：

```powershell
cd 项目/agentic-rag
python agent-lab/run_full_eval.py --skip-real-agent --output reports/W7_FULL_EVAL_OFFLINE.json
```

真实模型全套：

```powershell
cd 项目/agentic-rag
conda run -n fastapi-rag python agent-lab/run_full_eval.py --mini-claude-python D:/develop/Anaconda3/envs/fastapi-rag/python.exe --output reports/W7_FULL_EVAL.json
```

单独生成 ContextPack：

```powershell
python agent-lab/build_context_pack.py --case eval-harness/cases/case_004_empty_title_sentiment --mode doc_rag_plus_ast --output reports/case_004_CONTEXT_PACK.md
```

单独看检索指标：

```powershell
python agent-lab/eval_context_pack.py --output reports/W6_CONTEXT_METRICS.json
```

单独跑 Mini Claude 真 Agent：

```powershell
conda run -n fastapi-rag python agent-lab/run_mini_claude_context_eval.py --api-base http://127.0.0.1:11434/v1 --api-key ollama --model qwen2.5-coder:7b
```

## 下一步学习顺序

建议按这个顺序学，不要跳：

1. 读懂 `case_004_empty_title_sentiment` 的 issue、knowledge、repo_before、tests。
2. 跑 `build_context_pack.py`，看 ContextPack 里到底给了 Agent 什么。
3. 跑 `eval_context_pack.py`，理解 doc/symbol/constraint recall。
4. 跑 `run_agent_task.py --mode doc_rag_plus_ast`，理解 deterministic patch + AST Guard + unittest。
5. 跑 `run_openai_context_eval.py`，理解 qwen 直连模型生成 patch。
6. 跑 `run_mini_claude_context_eval.py`，理解真 Agent 为什么仍可能失败，以及 fallback 为什么必要。
7. 跑 `ingest_knowledge.py` 和 `eval_knowledge_qa.py`，理解知识库管理不是乱存文件，而是 manifest、hash、metadata、symbol linking 和 QA。
8. 最后再考虑 repair loop、更多真实 case、RAGFlow connector 同步。

知识库管理的实现细节见：

```text
docs/KNOWLEDGE_MANAGEMENT.md
```

## 面试或汇报时不要这样讲

不要说：

```text
我做了一个代码 RAG，能让 Agent 找到代码。
```

这句话太普通，而且会被问“grep 不也可以吗？”

更好的说法是：

```text
我做的是一个面向私有科研项目的 Agent Context Layer。
它把历史 issue、实验记录、论文笔记和 AST 函数级代码索引结合起来，
在本地小模型 Agent 修改代码前生成结构化 ContextPack。
实验中，单独使用文档 RAG 无法定位函数，单独使用 AST RAG 缺少历史约束，
而 doc_rag_plus_ast 在 4 个 case 上达到 4/4。真实 qwen2.5-coder:7b
接入 Mini Claude 后仍出现只读文件不修改的问题，因此我加入了 AST Guard、
unittest harness 和 fallback 机制，保证失败可检测、修改可兜底。
```

这才是这个项目现在最有价值的表达。
