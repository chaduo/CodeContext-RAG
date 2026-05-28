# RAGFlow Hook 点定位笔记

日期：2026-05-23

目标：先不急着改 RAGFlow，先知道以后应该改哪里。今天重点是把 RAG 的链路和 RAGFlow 源码位置对应起来。

## 0. RAG 最小链路

RAG 可以先按这一条线理解：

```text
文档
  -> parser/chunker 解析和切块
  -> chunks
  -> embedding 生成向量
  -> vector store 保存 chunk 和向量
  -> retriever 根据用户问题召回 top-k chunks
  -> reranker 对候选 chunks 二次排序
  -> prompt builder 把 chunks 拼进提示词
  -> generator 调用大模型回答
  -> citation 把答案和来源 chunk 关联起来
```

昨天遇到的现象可以映射到这条链路：

- 文件显示有分块：说明 parser/chunker 至少跑通了。
- 日志出现 `Generate embedding error`：说明卡在 embedding，不是切块失败。
- 问答答不到 `memory.py`：通常是 retriever 没召回正确 chunk，或者聊天应用没有绑定正确知识库。
- 回答引用 `Fig. 1`：说明 answer pipeline 和 citation 已经工作，但引用质量取决于召回 chunk。

## 1. Hook: chunker

- 文件：
  - `rag/svr/task_executor.py`
  - `rag/app/naive.py`
- 函数/类：
  - `task_executor.build_chunks(task, progress_callback)`
  - `naive.chunk(filename, binary=None, ..., parser_config=...)`
- 输入：
  - `task["parser_id"]`
  - `task["name"]`
  - 文件二进制内容 `binary`
  - `parser_config`
- 输出：
  - `chunks: list[dict]`
  - 每个 chunk 后续会进入 embedding 和索引。
- 当前逻辑：
  - `build_chunks()` 根据 `task["parser_id"]` 从 `FACTORY` 里选择 chunker。
  - Python 文件在 `rag/app/naive.py` 中命中这一类后缀：

```python
.(txt|py|js|java|c|cpp|h|php|go|ts|sh|cs|kt|sql)
```

  - `.py` 已经在 `naive.chunk()` 中接入 Python AST symbol chunker。
  - 触发条件是文件名以 `.py` 结尾，并且 `parser_config.code_ast_chunk=True`。目前默认开启。
  - AST chunker 会提取 class、function、method，生成包含 `File`、`Symbol`、`Type`、`Lines`、`ParentClass` 的文本块。
  - AST chunker 的输出仍然交给 RAGFlow 原有 `tokenize_chunks()`，因此后续 embedding、索引、检索链路不用改。
- fallback 逻辑：
  - 如果 `.py` 语法错误，捕获 `SyntaxError`，记录 warning，然后回退到 `TxtParser()`。
  - 如果 AST chunker 运行异常，记录 warning，然后回退到 `TxtParser()`。
  - 如果 `parser_config.code_ast_chunk=False`，直接走 RAGFlow 默认文本 chunk。
  - 非 Python 文本/代码文件，例如 `.txt`、`.js`、`.java`，仍然走默认 `TxtParser()`。
- 风险：
  - RAGFlow 的 chunk dict 字段不只是 `content`，还要包含 `content_with_weight`、`docnm_kwd` 等索引字段。
  - AST chunker 只覆盖 Python，不能直接覆盖 Go、JS、Java。
  - 代码文件太短时，AST 切块可能比朴素切块收益不明显。
- 已验证结果：
  - `sample_agent.py` 上传后生成 4 个 symbol chunk：`Agent`、`Agent.run`、`Agent.plan`、`fetch_data`。
  - Retrieval Test 中 `Agent.run` 和 `fetch_data` 都做到 `symbol_hit@1`。
  - Chat 绑定正确知识库后，可以回答 `Agent.run` 位于 `sample_agent.py` 的 2-3 行。
  - Ablation 对比：`code_ast_chunk=True` 生成 4 个带 symbol metadata 的 chunk；`code_ast_chunk=False` 生成 1 个普通文本 chunk。
  - 坏语法 `broken.py` 验证：触发 `Python AST chunker fallback` warning，最终 `chunks=1`、`has_symbol=False`、callback 为 `Finish parsing.`。
  - `.txt` 非影响验证：`note.txt` 最终 `chunks=1`、`has_symbol=False`、callback 为 `Finish parsing.`，没有进入 AST chunker。
- W2 二开价值：
  - 让 `memory.py`、`session.py`、`agent.py` 按函数/类召回，而不是按固定 token 切碎。
  - metadata 可以带 `symbol_name`、`symbol_type`、`start_line`、`end_line`，方便回答“某函数在哪里”。

## 2. Hook: embedding

- 文件：
  - `rag/svr/task_executor.py`
- 函数/类：
  - `embedding(docs, mdl, parser_config=None, callback=None)`
- 输入：
  - `docs`: chunk 列表
  - `mdl`: embedding 模型封装
  - `parser_config`: 包含 `filename_embd_weight` 等参数
- 输出：
  - `token_count`
  - `vector_size`
  - 每个 chunk dict 会被写入向量字段。
- 当前逻辑：
  - 先取标题 `docnm_kwd` 做 title embedding。
  - 再取 `content_with_weight` 做正文 embedding。
  - 最后按 `filename_embd_weight` 把标题向量和正文向量加权融合。
- 错误来源：
  - 标准流程中，`Generate {} chunks` 后调用 `embedding()`。
  - 如果 embedding API 报错，会在同文件中记录：

```text
Generate embedding error:...
```

- 我能插入的方式：
  - 替换知识库 embedding 模型，例如本地 BGE / Ollama embedding / API embedding。
  - 在 `embedding()` 前后加日志，记录 chunk 数、平均长度、失败 chunk。
  - 给代码 chunk 增加标题权重，比如让 `symbol_name` 进入待 embedding 文本。
- 风险：
  - 换 embedding 模型后，旧知识库需要重建索引。
  - API embedding 容易遇到 SSL、quota、429。
  - 代码检索更依赖符号名和路径，单纯自然语言 embedding 可能不够。

## 3. Hook: retriever

- 文件：
  - `api/db/services/dialog_service.py`
  - `rag/nlp/search.py`
- 函数/类：
  - `async_chat(...)`
  - `Dealer.retrieval(...)`
  - `Dealer.search(...)`
- 输入：
  - 用户问题 `question`
  - embedding model `embd_mdl`
  - `kb_ids`
  - `top_n`
  - `top_k`
  - `similarity_threshold`
  - `vector_similarity_weight`
  - 可选 `doc_ids`
- 输出：
  - `kbinfos`
  - 主要结构：

```python
{
    "total": ...,
    "chunks": [...],
    "doc_aggs": [...]
}
```

- 当前逻辑：
  - `dialog_service.async_chat()` 在有知识库时调用 `retriever.retrieval()`。
  - `Dealer.retrieval()` 构造搜索请求：

```python
{
    "kb_ids": kb_ids,
    "doc_ids": doc_ids,
    "question": question,
    "vector": True,
    "topk": top,
    "similarity": similarity_threshold,
    "available_int": 1,
}
```

  - 返回的 chunk 含 `content_with_weight`、`docnm_kwd`、`similarity`、`vector_similarity`、`term_similarity` 等字段。
- 我能插入的方式：
  - 在进入 `retriever.retrieval()` 前做 Multi-Query：把一个问题扩展成多个检索 query。
  - 做 HyDE：先让 LLM 生成假想答案，再用假想答案检索。
  - 在 retrieval 后记录 top chunks，形成可解释的召回日志。
  - 对代码问答增加 query rewrite，例如把“主循环”扩展成 `main loop`, `while True`, `agent loop`。
- 风险：
  - Multi-Query 会增加 embedding 调用次数。
  - HyDE 会增加 LLM 调用成本。
  - query rewrite 过强可能召回噪声。

## 4. Hook: reranker

- 文件：
  - `api/db/services/dialog_service.py`
  - `rag/nlp/search.py`
  - `api/apps/restful_apis/chat_api.py`
- 函数/类：
  - `get_models(dialog)`
  - `Dealer.rerank_by_model(...)`
  - `Dealer.rerank_with_knn(...)`
- 输入：
  - 初召回结果 `sres`
  - 用户问题 `query`
  - `rerank_mdl`
  - `vector_similarity_weight`
- 输出：
  - 重新计算后的 `similarity`
  - 同时保留 `term_similarity` 和 `vector_similarity`
- 当前逻辑：
  - 如果 `dialog.rerank_id` 存在，`get_models()` 会构造 `rerank_mdl`。
  - `Dealer.retrieval()` 中如果有 `rerank_mdl`，会走 `rerank_by_model()`。
  - 如果没有外部 reranker，ES 路径会用 KNN 分数和 token 相似度混合。
  - 聊天应用默认参数：

```python
top_n = 6
top_k = 1024
similarity_threshold = 0.1
vector_similarity_weight = 0.3
rerank_id = ""
```

- 我能插入的方式：
  - 接 BGE reranker 或其他本地 reranker。
  - 记录 rerank 前后 top chunks 变化。
  - 做 A/B：无 rerank、BGE rerank、代码专用规则 rerank。
- 风险：
  - reranker 输入通常有长度限制。
  - rerank 候选太多会慢。
  - reranker 模型不一定懂代码结构，最好配合 AST metadata。

## 5. Hook: answer pipeline / citation

- 文件：
  - `api/db/services/dialog_service.py`
  - `rag/prompts/generator.py`
  - `rag/nlp/search.py`
  - `rag/prompts/citation_prompt.md`
  - `rag/prompts/citation_plus.md`
- 函数/类：
  - `kb_prompt(kbinfos, max_tokens, hash_id=False)`
  - `citation_prompt(...)`
  - `message_fit_in(...)`
  - `Dealer.insert_citations(...)`
  - `async_chat.decorate_answer(...)`
- 输入：
  - `kbinfos["chunks"]`
  - `prompt_config["system"]`
  - 用户问题
  - LLM 输出答案
- 输出：
  - 拼入 system prompt 的知识库上下文
  - 最终答案
  - reference/citation 信息
- 当前逻辑：
  - `kb_prompt()` 把召回 chunk 转成类似下面的格式：

```text
ID: 0
├── Title: xxx.py
└── Content:
...
```

  - `dialog_service.async_chat()` 把知识放进：

```python
kwargs["knowledge"] = "\n------\n" + "\n\n------\n\n".join(knowledges)
```

  - 然后用 `prompt_config["system"].format(**kwargs)` 生成 system prompt。
  - 答案生成后，`insert_citations()` 会把答案句子和 chunks 做相似度匹配，生成引用。
- 我能插入的方式：
  - 在 `kb_prompt()` 中加入代码 metadata，例如 `symbol_name`、`start_line`。
  - 在生成后加自评估日志：问题、召回 chunks、最终答案是否引用到正确文件。
  - 修改 citation prompt，让模型更倾向于引用文件名和符号名。
- 风险：
  - prompt 太长会被 `message_fit_in()` 截断。
  - citation 是后处理，不代表答案一定真的来自正确 chunk。
  - 加太多 metadata 会挤占正文 token。

## 6. Day 5 你真正要理解的几个概念

### top_k 和 top_n

- `top_k`：初召回候选数量，可以很大，例如 1024。
- `top_n`：最终喂给模型的 chunk 数量，例如 6。

你可以理解为：

```text
top_k = 先捞一大批候选
top_n = 最后只把最有用的几块塞给 LLM
```

### similarity_threshold

低于阈值的 chunk 会被过滤。阈值太高可能“知识库中未找到答案”，阈值太低可能召回噪声。

### vector_similarity_weight

RAGFlow 会混合两种信号：

- 向量相似度：语义像不像。
- 词面相似度：关键词是否匹配。

代码场景里，词面相似度很重要，因为 `save_session`、`load_session`、`check_edit` 这些符号名必须精确匹配。

### reranker

retriever 是粗排，reranker 是精排。工程上常见做法是：

```text
embedding retriever 召回 50~200 个候选
reranker 精排
取前 5~10 个给 LLM
```

### 为什么代码 RAG 更适合 AST 结构化切块

普通切块只知道“每 128 或 512 token 切一块”。AST 切块知道：

- 这是函数还是类。
- 函数名是什么。
- 起止行号在哪里。
- 一个函数体不要被随便切断。

所以代码问答里，AST chunker 能让问题“`check_edit` 做了什么检查”更容易召回到完整函数，而不是召回到函数中间的一小段。

## 7. 今天的验收记录

至少 5 个 hook 点：

- chunker：`rag/svr/task_executor.py::build_chunks`，`rag/app/naive.py::chunk`
- embedding：`rag/svr/task_executor.py::embedding`
- retriever：`api/db/services/dialog_service.py::async_chat`，`rag/nlp/search.py::Dealer.retrieval`
- reranker：`rag/nlp/search.py::Dealer.rerank_by_model`
- answer pipeline/citation：`rag/prompts/generator.py::kb_prompt`，`rag/nlp/search.py::Dealer.insert_citations`

下一步建议：

1. 先手动追一遍上传 `agent.py` 时的链路：`task_executor -> naive.chunk -> embedding -> insert_chunks`。
2. 再追一遍提问 `memory.py 负责什么` 时的链路：`async_chat -> retriever.retrieval -> kb_prompt -> LLM -> insert_citations`。
3. 明天或 W2 再开始改 chunker，不要今天就改 RAGFlow 主流程。
