# rag-baseline

这是 Day 5 下午用的小 RAG baseline。它的目标不是替代 RAGFlow，而是让你用最少代码理解 RAG 的核心链路。

## 你要观察什么

```text
读取文件 -> 朴素切块 -> 简单向量化 -> top-k 检索 -> 输出上下文
```

这个 baseline 故意不做：

- UI
- 权限
- 数据库
- Docker
- 复杂服务
- 大模型回答

因为今天最重要的是先看清楚“问题是怎么找到 chunk 的”。

## 建议练习

1. 把几个 `.py` 或 `.md` 文件放进 `data/`。
2. 运行：

```powershell
python baseline.py "memory.py 负责什么"
```

3. 看输出的 top chunks 是否来自正确文件。
4. 再问：

```powershell
python baseline.py "check_edit 做了哪些检查"
```

5. 对比 RAGFlow 里的召回结果。

## 今天不要急着优化

这个 baseline 用的是轻量词袋向量，不是强语义 embedding。它适合学习流程，不适合作为最终项目亮点。

等你理解链路后，再替换成：

- 本地 BGE embedding
- Ollama embedding
- API embedding
- AST chunker
- reranker

## 复盘问题

- chunk 太大时，召回是否不精确？
- chunk 太小时，答案是否缺上下文？
- 只靠关键词时，中文问题能不能找到英文函数名？
- 如果把 `symbol_name` 加进 chunk 文本，召回是否变好？
