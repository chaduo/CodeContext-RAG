# Agent RAG Design

## 1. 目标

把 RAG 从“问答检索”推进到“Coding Agent 编辑前上下文供给”。

```text
user coding task
  -> retrieve related code context
  -> inject context into Agent prompt
  -> Agent generates patch
  -> AST Guard checks patch
  -> Harness runs tests
```

## 2. 注入位置

Mini Claude Code 的主循环可以理解成：

```text
Plan
  -> Act(tool call)
  -> Observe(tool result)
  -> Continue
```

RAG context 最适合注入在每个 coding task 的第一轮计划前：

```text
System prompt
User task
Retrieved code context
```

这样 Agent 在决定 grep 什么、读哪个文件、改哪个函数前，已经拿到候选 `file/symbol/lines/content`。

这里的 RAG 不是替代 Mini Claude Code 的 grep/read file 工具，而是给第一轮计划提供候选排序。对明确写出函数名的任务，grep 往往已经够用；对只描述业务行为、关键词又出现在多个相似文件中的任务，AST RAG 的价值是提前指出更可能的编辑 symbol。

## 3. 当前最小实现

当前先不直接改 Mini Claude Code 的大主循环，而是在 `agent-lab` 中实现同样的工程链路：

```text
retrieve_context()
generate_patch()
AST Guard
unittest harness
```

这里的 `generate_patch()` 暂时是 deterministic patch，后续替换成真实 LLM/Agent 即可。

## 4. 为什么这样做

直接改 Agent 主循环容易同时引入太多变量：LLM 稳定性、工具调用、文件权限、测试环境、RAG 质量。

先做 `agent-lab` 的好处是：

- 固定 Agent 输入输出接口。
- 固定 patch 验证接口。
- 可以独立比较 `no_rag / grep_agent / token_rag / ast_rag`。
- 后续真实 Agent 只需要替换 patch 生成器。
