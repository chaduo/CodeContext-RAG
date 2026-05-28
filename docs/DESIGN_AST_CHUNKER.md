# Design: RAGFlow Python AST Symbol Chunker

日期：2026-05-24

状态：W2 Day 1 初稿

## 1. 背景

当前 RAGFlow 默认可以处理 `.py` 文件，但 Python 代码会进入通用文本解析路径：

```text
rag/app/naive.py
  .(txt|py|js|java|c|cpp|h|php|go|ts|sh|cs|kt|sql)
  -> TxtParser()
  -> naive_merge()
  -> tokenize_chunks()
```

这条路径适合普通文本，但不理解代码结构。它不知道：

- 这段代码是函数还是类。
- 函数名是什么。
- 起止行号在哪里。
- 一个函数体是否被切断。
- 这个方法属于哪个类。

W1 baseline 证明了这个问题：

```text
token_only:
file_hit@1: 15/30
symbol_hit@1: 0/22

ast_metadata:
file_hit@1: 25/30
symbol_hit@1: 11/22
```

结论：

> 代码 RAG 不能只依赖固定 token 切块，需要 AST symbol chunker 把代码切成可定位、可引用、可评测的函数/类/方法 chunk。

## 2. 设计目标

### 2.1 必须实现

- Python 文件按 AST 切成 class/function/method chunk。
- 每个 chunk 保留完整代码片段。
- 每个 chunk 带结构化 metadata。
- 语法解析失败时回退 RAGFlow 默认文本 chunker。
- 非 Python 文件不受影响。
- 复用 W1 的 30 条 eval set 做对比评测。

### 2.2 暂不实现

- Java/Go/JS 等多语言 AST。
- 完整 CodeGraph。
- HyDE / Multi-Query。
- Reranker 接入。
- UI 配置项。

原因：

> W2 的重点是验证 RAGFlow 默认 chunker 与 Python AST chunker 的差异，不把 scope 扩散到高级检索策略。

## 3. 输入与输出

### 3.1 输入

```text
file_path: str
code: str
parser_config: dict
```

可选配置：

```python
{
    "include_methods": True,
    "include_classes": True,
    "include_functions": True,
    "fallback_to_default": True,
}
```

### 3.2 输出

AST chunker 的中间结构：

```python
{
    "file_path": "agent.py",
    "symbol_name": "Agent._chat_openai",
    "symbol_type": "method",
    "parent_class": "Agent",
    "start_line": 123,
    "end_line": 260,
    "content": "async def _chat_openai(...):\n    ...",
}
```

建议 metadata schema：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `file_path` | str | 源文件路径 |
| `symbol_name` | str | 函数/类/方法名，方法使用 `Class.method` |
| `symbol_type` | str | `class` / `function` / `method` |
| `parent_class` | str/null | 方法所属类；顶层函数为空 |
| `start_line` | int | 1-based 起始行 |
| `end_line` | int | 1-based 结束行 |
| `content` | str | 完整代码片段 |
| `fallback_reason` | str/null | 仅 fallback chunk 使用 |

## 4. RAGFlow 接入点

### 4.1 推荐接入点 A：`rag/app/naive.py::chunk`

当前 `.py` 文件在 `naive.chunk()` 中命中通用文本分支：

```text
elif re.search(r"\.(txt|py|js|java|c|cpp|h|php|go|ts|sh|cs|kt|sql)$", filename, re.IGNORECASE):
    sections = TxtParser()(...)
```

建议插入：

```text
if filename.lower().endswith(".py") and parser_config.get("code_ast_chunk", True):
    try:
        return python_ast_chunk(filename, binary, parser_config)
    except SyntaxError:
        fallback to current TxtParser path
```

优点：

- 接入点直接。
- 只影响 `.py` 文件。
- 非 Python 文件保留默认行为。

风险：

- 需要保证输出 chunk dict 满足后续 embedding/index 需要。
- RAGFlow chunk 字段不止 `content`，还涉及 `content_with_weight`、`docnm_kwd` 等。

### 4.2 备选接入点 B：新增 parser 类型

在 RAGFlow parser factory 中新增：

```text
code_ast
```

优点：

- 用户可在知识库配置中选择代码专用 parser。
- 不影响默认 naive parser。

风险：

- 需要理解 RAGFlow parser 注册、UI 配置和任务配置字段。
- W2 时间成本较高。

### 4.3 备选接入点 C：离线预处理

先不改 RAGFlow，离线把代码转成 Markdown/JSON：

```markdown
# agent.py::Agent._chat_openai

metadata:
file_path: agent.py
symbol_name: Agent._chat_openai
symbol_type: method
start_line: 123
end_line: 260

```python
...
```
```

优点：

- 风险最低。
- 可快速验证 RAGFlow 对结构化输入的检索效果。

风险：

- 不是真正的 RAGFlow chunker 二开。
- metadata 可能只能以文本形式进入，不一定进入可过滤字段。

## 5. RAGFlow Chunk 字段映射

AST chunker 的输出需要转换成 RAGFlow 能索引的 chunk dict。

建议映射：

```python
{
    "content_with_weight": (
        f"File: {file_path}\n"
        f"Symbol: {symbol_name}\n"
        f"Type: {symbol_type}\n"
        f"Lines: {start_line}-{end_line}\n\n"
        f"{content}"
    ),
    "docnm_kwd": file_path,
    "symbol_name_kwd": symbol_name,
    "symbol_type_kwd": symbol_type,
    "start_line_int": start_line,
    "end_line_int": end_line,
}
```

说明：

- `content_with_weight` 参与 embedding。
- `docnm_kwd` 让文件名进入检索权重。
- `symbol_name_kwd` 便于后续 metadata filter 或 citation 展示。
- 行号字段便于回答中引用。

需要确认：

```text
RAGFlow 索引 schema 是否允许新增 *_kwd / *_int 字段。
如果不允许新增字段，先把 symbol metadata 写进 content_with_weight。
```

## 6. Fallback 策略

### 6.1 语法错误

如果 `ast.parse(code)` 抛出 `SyntaxError`：

```text
fallback to TxtParser + naive_merge + tokenize_chunks
```

同时记录：

```text
fallback_reason: syntax_error
```

### 6.2 空 chunk

如果 AST 解析成功，但文件没有 class/function：

```text
fallback to default text chunker
```

原因：

- 可能是配置文件。
- 可能是脚本只有顶层语句。
- 可能是常量定义文件。

### 6.3 超大函数

如果单个函数过长：

方案：

```text
先保留完整函数 chunk
再额外生成 child chunks
```

W2 暂不做 child chunk，只记录风险。

### 6.4 类与方法重复

如果同时输出 class chunk 和 method chunk，可能重复索引。

W2 方案：

```text
输出 class chunk 用于类级问答
输出 method chunk 用于方法级定位
评测时观察重复 chunk 是否影响排序
```

后续优化：

```text
class chunk 只保留类签名和字段摘要
method chunk 保留完整方法体
```

## 7. 评测计划

复用 W1 评测集：

```text
rag-baseline/eval_set/code_queries.json
```

对比三组：

| 模式 | 说明 |
| --- | --- |
| `ragflow_default` | RAGFlow 默认 `.py -> TxtParser -> naive_merge` |
| `baseline_token_only` | 本地 token chunk baseline |
| `ast_metadata` | AST Symbol Chunker |

核心指标：

```text
file_hit@1
file_hit@3
symbol_hit@1
symbol_hit@3
content_hit@1
content_hit@3
file_mrr
symbol_mrr
```

验收目标：

```text
file_hit@1 >= token_only baseline
symbol_hit@1 > 0
symbol_hit@3 > symbol_hit@1
能够展示 file_path + symbol_name + line range
```

当前 baseline：

```text
token_only file_hit@1: 15/30
token_only symbol_hit@1: 0/22
ast_metadata file_hit@1: 25/30
ast_metadata symbol_hit@1: 11/22
```

## 8. 工程风险

### 8.1 RAGFlow schema 风险

问题：

RAGFlow chunk dict 字段可能被固定 schema 限制。

应对：

- 先查索引字段。
- 新字段失败时，把 metadata 写进 `content_with_weight`。
- 用 citation 展示时再从文本中解析。

### 8.2 检索噪声

问题：

`extract_symbols` 和 `chunk_python_code` 都有 `functions/classes` 相关词，可能互相干扰。

应对：

- 增加 `symbol_type`。
- 增加文件职责摘要。
- 后续接 reranker。

### 8.3 跨文件问题

问题：

单个 AST chunk 不能解决跨文件流程。

应对：

- W2 记录失败 case。
- W6/W7 引入 CodeGraph：import/call/class 关系。

### 8.4 重复 chunk

问题：

class chunk 与 method chunk 可能重复。

应对：

- W2 先保留，评测观察。
- 后续拆分 class summary 与 method body。

### 8.5 性能

问题：

AST 解析本身很快，但大仓库增量索引需要考虑文件变更。

应对：

- 用 file hash / mtime 做增量判断。
- 只重建变更文件的 chunks。

## 9. W2 分步计划

### Day 1

- 完成本文档初稿。
- 明确 RAGFlow `.py` 默认路径。
- 固化 W1 baseline 指标。

### Day 2

- 精读 RAGFlow chunker 输出字段。
- 找到 chunk dict 最小必需字段。

### Day 3

- 增强本地 AST chunker schema：
  - `parent_class`
  - `method`
  - `fallback_reason`

### Day 4

- 做离线 RAGFlow 输入预处理或最小代码 patch。

### Day 5

- 跑 eval。
- 对比 default/token/ast。

### Day 6

- 写 `reports/W2_AST_CHUNKER.md`。

### Day 7

- 整理失败 case。
- commit。

## 10. 今日学习总结

今天补的概念：RAG chunking strategy。

自己的理解：

> 普通 chunking 关注文本长度，AST chunking 关注代码结构。对自然语言文档来说，按 token 或段落切块通常够用；但对代码来说，一个函数被切断会破坏语义，一个函数名没有进入 metadata 会破坏定位能力。因此代码 RAG 的 chunker 不只是“切短”，而是要保留 symbol、行号和上下级关系。

面试可讲句：

> 我先用 baseline 证明 AST metadata 能显著提升代码检索定位能力，再把这个能力迁移到 RAGFlow 的 chunker hook 中，形成可落地的 Code RAG 二开方案。

## 11. RAGFlow 接入记录

接入文件：

```text
项目/ragflow-fork/rag/app/naive.py
```

接入方式：

```text
chunk(filename, binary, parser_config, ...)
  -> 如果 filename 是 .py 且 parser_config.code_ast_chunk 默认为 True
  -> 调用 _python_ast_symbol_chunks(filename, binary)
  -> 生成带 metadata 文本头的 Python symbol chunks
  -> tokenize_chunks(chunks, doc, ...)
  -> 进入 RAGFlow 原有 embedding / indexing / retrieval 链路
```

当前没有改 RAGFlow 的索引 schema，而是把 metadata 先写进 chunk 文本：

````text
File: sample.py
Symbol: Agent.run
Type: method
Lines: 2-3
ParentClass: Agent

```python
def run(self):
    ...
```
````

这样做的原因：

- 风险小：不需要改 Elasticsearch/Infinity 字段定义。
- 兼容强：`content_with_weight`、embedding、retrieval、citation 都能直接消费。
- 可回退：语法错误、空 symbol 文件、异常情况都回退到 RAGFlow 默认 `TxtParser -> naive_merge -> tokenize_chunks`。

容器验证结果：

```text
docker-ragflow-cpu-1:/ragflow/rag/app/naive.py
已包含 _python_ast_symbol_chunks / code_ast_chunk hook

probe 输出：
chunks 3
sample.py::Agent       Type: class
sample.py::Agent.run   Type: method
sample.py::fetch_data  Type: function
```

`chunk()` 链路验证：

```text
callbacks:
[(0.1, 'Start to parse.'), (0.8, 'Finish parsing with Python AST chunker.')]

chunks: 3
keys:
content_ltks
content_sm_ltks
content_with_weight
docnm_kwd
page_num_int
position_int
title_sm_tks
title_tks
top_int

content_with_weight 示例：
File: sample.py
Symbol: Agent
Type: class
Lines: 1-3
```

fallback 验证：

```text
输入：
def broken(:
    pass

日志：
WARNING:root:Python AST chunker fallback for broken.py: syntax error: invalid syntax

callbacks:
[(0.1, 'Start to parse.'), (0.8, 'Finish parsing.')]

结果：
chunks 1
回退到 TxtParser 默认文本 chunk。
```

本次验证指标：

```text
valid_python_ast_chunks: 3/3
chunk_dict_generation: pass
syntax_error_fallback: pass
```

本次要学会的核心链路：

```text
RAGFlow 上传文档
  -> task_executor 调用 parser/chunker
  -> naive.chunk 负责把原始文件变成 chunks
  -> tokenize_chunks 生成 content_with_weight/content_ltks
  -> embedding 对 content_with_weight 向量化
  -> insert_chunks 写入检索引擎
  -> 用户 query 检索到 chunk
  -> answer pipeline 把 chunk context 和 citation 拼进回答
```

下一步验收：

- 在 RAGFlow UI 重新上传或重新解析一个 `.py` 文件。
- 查看 chunk 内容是否出现 `File:`、`Symbol:`、`Type:`、`Lines:`。
- 用问题 `根据知识库回答：Agent 主循环在哪里？` 验证是否能命中函数/方法级信息。
- 观察日志中是否出现 `Finish parsing with Python AST chunker.`。
