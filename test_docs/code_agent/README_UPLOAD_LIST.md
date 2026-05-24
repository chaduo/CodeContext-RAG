# RAGFlow 第一批上传文档清单

把下列文件复制到本目录后，作为 RAGFlow 第一个知识库的测试数据。

## 推荐文件

来自 Mini Claude Code：

- `项目/claude-code-from-scratch-main/README.md`
- `项目/claude-code-from-scratch-main/agent/agent.py`
- `项目/claude-code-from-scratch-main/agent/memory.py`
- `项目/claude-code-from-scratch-main/agent/tools.py`
- `项目/claude-code-from-scratch-main/agent/session.py`

来自 W1 实验：

- `项目/claude-code-from-scratch-main/my_experiments/context_manager/manager.py`
- `项目/claude-code-from-scratch-main/my_experiments/ast_guard/guard.py`
- `项目/claude-code-from-scratch-main/my_experiments/ast_guard/ast_chunker.py`
- `项目/claude-code-from-scratch-main/my_experiments/ast_guard/REPORT.md`

## 上传后的测试问题

1. 这个项目的 Agent 主循环在哪里？
2. 工具调用结果是如何进入下一轮上下文的？
3. memory.py 负责什么？
4. session.py 如何保存和恢复会话？
5. AST Guard 做了哪些编辑前安全检查？
6. AST Chunker 输出了哪些 metadata？
7. 上下文压缩分为哪几层？
8. 为什么代码 RAG 更适合 AST 结构化切块？
