# W4 Agent RAG

日期：2026-05-25

## 1. 当前目标

> 证明 RAG context 可以进入 coding workflow，而不是停留在问答系统。

当前实现的是最小闭环：

```text
coding task -> retrieval context -> patch generation -> AST Guard -> harness
```

## 2. 当前模式

| Mode | Context | Patch behavior | Purpose |
|---|---|---|---|
| no_rag | 无上下文 | 不生成 patch | baseline |
| token_rag | token chunk | 生成坏语法 patch | 验证 Guard 拦截 |
| ast_rag | AST symbol chunk | 生成正确 patch | 验证上下文可用于编辑 |

## 3. Case 001

任务：

```text
math_utils.safe_divide(a, b) should return None when b == 0.
```

验收：

```text
python agent-lab/run_agent_task.py --case eval-harness/cases/case_001_safe_divide --mode ast_rag
```

实际结果：

| Mode | Retrieved context | Patch | Guard | Tests |
|---|---|---|---|---|
| no_rag | 0 | 未生成 | pass | fail |
| token_rag | math_utils.py token chunk | 生成坏语法 patch | blocked | not run |
| ast_rag | math_utils.py::safe_divide | 生成正确 patch | pass | pass |

AST RAG 检索结果：

```text
file_path: math_utils.py
symbol_name: safe_divide
score: 0.7268
```

测试结果：

```text
Ran 2 tests
OK
```

## 4. 当前结论

> 这一版先证明工程链路，而不是证明 LLM 智能。后续把 deterministic patch 替换为 Mini Claude Code 的真实 patch 输出后，就可以记录 no RAG / token RAG / AST RAG 的 patch 成功率、测试通过率和 token 消耗。

当前已经能说明：

> AST RAG context 可以把 coding task 定位到具体函数 `safe_divide`，并作为 patch 生成前的上下文输入。相比 token chunk，AST metadata 给出了更明确的编辑目标。

## 5. Suite 结果

新增 `case_002_normalize_username` 后，批量评测结果：

```text
no_rag:
  tests_passed = 0/2

token_rag:
  tests_passed = 0/2

ast_rag:
  tests_passed = 2/2
```

AST RAG 命中的 symbol：

```text
case_001_safe_divide -> math_utils.py::safe_divide
case_002_normalize_username -> user_utils.py::normalize_username
```

结论：

> 在当前 deterministic agent 实验里，AST RAG 能把两个 coding task 都定位到具体目标函数，并生成可通过测试的 patch；token RAG 虽然能召回文件，但缺少 symbol 级编辑目标，生成 patch 的稳定性更差。
