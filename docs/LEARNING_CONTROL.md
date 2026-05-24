# CodeContext-Agent 学习总控

> 2026-05-24 更新：后续每天执行以 `docs/ROADMAP_V2.md` 为唯一主控计划。旧的 `W2-W8详细计划.md` 只作为历史参考。

> 2026-05-24 补充：后续学习除了 RAG/Agent 主线，还要固定覆盖开发岗工程能力：系统设计、性能与成本优化、并发、日志、监控、部署、故障排查和 ROI 评估。详细映射见 `docs/ENGINEERING_SKILL_MAP.md`，每日检查卡见 `docs/notion/ENGINEERING_CHECKLIST.md`。

日期：2026-05-24

这个文件是后续学习的唯一总控入口。每天开始前先看这里，避免在实验中间偏离主线。

## 1. 当前主线

主项目不是从零写 RAG，而是：

> 基于 RAGFlow fork 做代码知识库二开，围绕代码检索质量、结构化 chunk、评测闭环和 Agent patch 验证形成工程化项目。

当前核心故事：

```text
代码文档入库
  -> RAGFlow / baseline 切块
  -> AST metadata 结构化增强
  -> 检索评测 Hit@K / symbol_hit@K
  -> 后续接入 RAGFlow 二开
  -> 再接 Agent patch + AST Guard + harness
```

## 2. 已完成进度

### W1 Day 1：Tool Call 修复

状态：已完成。

作用：证明能处理 Agent 工具调用不稳定问题。

### W1 Day 2：Context Manager

状态：已完成。

已有结果：

```text
no_compression: 48355 tokens
budget_only: 18550 tokens, saved 61.64%
budget_plus_stale_snip: 1963 tokens, saved 95.94%
key_fact_retention: 4/5
```

作用：证明理解长上下文压缩和信息保留。

### W1 Day 3：AST Guard + AST Chunker

状态：已完成。

已有结果：

```text
bad patch blocked: 10/10
good patch accepted: 10/10
```

AST Chunker metadata：

```text
file_path
symbol_name
symbol_type
start_line
end_line
content
```

### W1 Day 4：RAGFlow 本地跑通

状态：已完成。

已有结果：

```text
RAGFlow local: http://localhost
知识库 mini-claude-code-rag 已完成代码文档问答验证
已定位 Gemini SSL / 429 / 知识库污染等问题
```

### W1 Day 5：RAGFlow Hook + RAG baseline

状态：已完成，并额外做了一个增强实验。

产出：

```text
docs/RAGFLOW_HOOKS.md
rag-baseline/baseline.py
rag-baseline/eval_retrieval.py
rag-baseline/eval_set/code_queries.json
```

当前小型评测结果：

```text
token_only:
file_hit@1: 4/6
content_hit@1: 1/5
symbol_hit@1: 0/5

ast_metadata:
file_hit@1: 6/6
content_hit@1: 4/5
symbol_hit@1: 5/5
```

结论：

> token chunk 可以粗略找到文件，但没有结构化 symbol_name，无法函数级定位。AST chunk + symbol metadata 能把代码 RAG 从文件级召回推进到函数级定位。

## 3. 当前所处位置

现在进入：

```text
W1 Day 6：构建更完整 eval set + 跑可复现基线
```

注意：我们已经提前做了一版 6 条 query 的 mini eval，但这还不能替代正式 Day 6 的 30 条 eval set。

## 4. Day 6 今日目标

今天只做三件事：

```text
1. 把 6 条 mini eval 扩展成 30 条代码问答评测集
2. 把评测集分成明确类型：文件职责、函数定位、跨文件流程、细节事实、干扰问题
3. 用 baseline 跑出 token_only vs ast_metadata 的第一版完整对比
```

今日不做：

```text
不改 RAGFlow 主流程
不接 HyDE
不接 Multi-Query
不接复杂 reranker
不做 UI
不引入新技术栈
```

## 5. Day 6 执行清单

### Step 1：补齐正式 eval set

目标文件：

```text
rag-baseline/eval_set/code_queries.json
```

数量目标：

```text
当前 6 条 -> 扩展到 30 条
```

类型分布：

```text
file_role: 8 条
symbol_location: 8 条
cross_file_flow: 6 条
detail_fact: 4 条
distractor: 4 条
```

### Step 2：扩展 eval schema

建议给每条 case 增加字段：

```json
{
  "id": "q001",
  "query": "...",
  "type": "symbol_location",
  "difficulty": "easy",
  "expected_file": "...",
  "expected_symbols": []
}
```

### Step 3：更新 eval_retrieval.py

在报告里按 type 分组统计：

```text
overall file_hit@1
overall symbol_hit@1
by_type file_hit@1
by_type symbol_hit@1
```

### Step 4：写 Day 6 报告

目标文件：

```text
reports/W1_BASELINE.md
```

必须包含：

```text
数据集说明
指标定义
token_only 结果
ast_metadata 结果
失败 case 分析
下一步进入 RAGFlow 二开的意义
```

## 6. RAG 知识贯穿线

从今天开始，每天的学习都必须包含 20-30 分钟 RAG 概念补充，并且和当天代码任务绑定。

### Day 6 必补：Retrieval Evaluation

今天必须理解：

```text
Hit@K
MRR
file_hit
content_hit
symbol_hit
为什么 symbol_hit 比 content_hit 更适合代码 RAG
```

今天的理解句：

> 对代码 RAG 来说，找到包含函数名的文本还不够；系统必须结构化知道这是哪个 symbol，才能支持函数级定位、引用和后续自动编辑。

### Day 7 必补：RAG Failure Analysis

要理解：

```text
召回失败
切块失败
embedding 失败
rerank 失败
prompt 拼接失败
答案幻觉
citation 错误
```

### W2 必补：Production RAG

要理解：

```text
chunking strategy
metadata filtering
hybrid search
reranking
query rewrite
RAG eval
observability
```

## 7. 优化规则

如果后续发现更好的方案，先按这个标准判断：

```text
是否服务 RAGFlow 二开主线？
是否能产生可复现实验数据？
是否能进入简历或面试叙事？
是否会拖慢当前周的交付？
```

只有前三项为是、最后一项为否，才加入计划。

当前优化意见：

```text
HyDE / Multi-Query 暂时后移。
当前优先做 AST metadata + evaluation。
先把 30 条 eval set 和指标闭环做好，再接 RAGFlow 改造。
```

## 8. 每日固定节奏

每天按这个顺序：

```text
1. 5 分钟：确认今天对应 Day X
2. 20 分钟：补一个 RAG 概念
3. 2-3 小时：完成一个可运行功能
4. 1 小时：跑一个可复现实验
5. 30 分钟：写报告或 Notion 复盘
```

每天结束必须留下：

```text
一个命令
一个结果
一个指标
一句面试可讲结论
```

每天结束额外检查个人品牌交付：

```text
1. 是否需要 commit
2. commit message 应该怎么写
3. 是否有一段可以放进 README / Blog / Notion
4. 是否有一个真实指标可以进入简历素材库
```

个人品牌计划见：

```text
docs/BRAND_AND_DELIVERY.md
```

## 9. 当前下一步

Day 6 已完成：

```text
正式评测集扩展到 30 条
eval_retrieval.py 支持 by_type 统计
reports/W1_BASELINE.md 已生成
```

下一步从这里开始：

```text
W1 Day 7：W1 复盘 + 产物整理 + 进入 W2 设计准备。
```

优先任务：

```text
1. 整理 W1_REVIEW.md
2. 检查 RAGFLOW_HOOKS.md 是否可直接支撑 W2
3. 检查 reports/W1_BASELINE.md 是否包含真实指标
4. 开始 docs/DESIGN_AST_CHUNKER.md
```
